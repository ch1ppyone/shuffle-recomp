package dev.ch1ppy.sonicshuffle;

import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.widget.Toast;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.*;
import java.nio.charset.StandardCharsets;

final class Mods {
    static final int PICK_ZIP=101;
    final boolean available;
    private final MainActivity host;
    private final SharedPreferences prefs;
    private final ModFiles files;
    private final Runnable changed;
    private final String[] labels={"New VS modes","19 characters","Station Square","City Escape","Russian","HD mod textures"};

    Mods(MainActivity host,SharedPreferences prefs,Runnable changed) throws IOException {
        this.host=host;
        available=new File(host.getApplicationInfo().nativeLibraryDir,"libstation.so").isFile();
        this.prefs=prefs;
        this.changed=changed;
        int n=ModFiles.NAMES.length;
        String[] hashes=new String[n];
        int[] sizes=new int[n],counts=new int[n];
        try(BufferedReader reader=new BufferedReader(new InputStreamReader(
                host.getAssets().open("packs.json"),StandardCharsets.UTF_8))) {
            StringBuilder json=new StringBuilder();
            for(String line;(line=reader.readLine())!=null;) json.append(line);
            JSONObject catalog=new JSONObject(json.toString());
            for(int i=0;i<n;i++) {
                JSONObject pack=catalog.getJSONObject(ModFiles.NAMES[i]);
                hashes[i]=pack.getString("sha256");
                counts[i]=pack.getInt("count");
                sizes[i]=pack.getInt("bytes");
            }
        } catch(JSONException e) { throw new IOException("Invalid mod catalog",e); }
        files=new ModFiles(new File(host.getNoBackupFilesDir(),"packs"),hashes,sizes,counts);
    }

    String selection() {
        if (!available) return "";
        StringBuilder codes=new StringBuilder();
        for(int i=0;i<ModFiles.NAMES.length;i++)
            if(files.pack(i).isDirectory() && prefs.getBoolean(files.hashes[i],false))
                codes.append(ModFiles.CODES.charAt(i));
        if(codes.length()>0 && prefs.getBoolean("modHD",false)) codes.append('H');
        return codes.toString();
    }

    String names(String selection) {
        java.util.List<String> values=new java.util.ArrayList<>();
        for (int i=0;i<ModFiles.CODES.length();i++)
            if (selection.indexOf(ModFiles.CODES.charAt(i))>=0) values.add(labels[i]);
        return String.join(", ",values);
    }

    private static boolean gameplay(String code) {
        return !code.replace("U","").replace("H","").isEmpty();
    }

    File saves(File original) {
        String code=selection();
        if (code.isEmpty() || (!"USA".equals(host.region()) && !gameplay(code))) return original;
        return new File(original,"Mods/"+code);
    }

    void show() {
        String[] names=labels.clone();
        boolean[] checked=new boolean[names.length];
        for(int i=0;i<ModFiles.NAMES.length;i++) {
            if(!files.pack(i).isDirectory()) names[i]+="  ·  Import ZIP";
            else checked[i]=prefs.getBoolean(files.hashes[i],false);
        }
        checked[5]=prefs.getBoolean("modHD",false);
        new AlertDialog.Builder(host).setTitle("Mods  •  3.0")
            .setMultiChoiceItems(names,checked,(dialog,i,on)->{
                if(i<5 && !files.pack(i).isDirectory()) {
                    dialog.dismiss();
                    host.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"),PICK_ZIP);
                    return;
                }
                prefs.edit().putBoolean(i==5?"modHD":files.hashes[i],on).apply();
                changed.run();
            }).setPositiveButton("Done",null).show();
    }

    void install(Uri uri) {
        AlertDialog progress = host.showProgress(R.string.mods_title, R.string.installing_mod);
        new Thread(()->{
            String result;
            try(InputStream input=host.getContentResolver().openInputStream(uri)) {
                if(input==null) throw new IOException("Cannot read this file.");
                int i=files.install(input);
                prefs.edit().putBoolean(files.hashes[i],true).apply();
                result=labels[i]+" enabled.";
            } catch(IOException | SecurityException e) {result=e.getMessage();}
            String message=result;
            host.finishProgress(progress, () -> {
                changed.run();
                Toast.makeText(host,message,Toast.LENGTH_LONG).show();
                show();
            });
        },"install-mod").start();
    }

    private void menuTextures(String path, File textures) throws IOException {
        String[] names=host.getAssets().list(path);
        if (names!=null) for (String name:names)
            host.copyAssetFile(path+"/"+name,new File(textures,name));
    }

    private File language(DiscReader reader, String region, boolean hd, boolean russian) throws IOException {
        File root=new File(host.getCacheDir(),"region-language");
        if (root.exists()) ModFiles.discard(root);
        File mod=new File(root,"disc");
        if (!mod.mkdirs()) throw new IOException("Unable to create the language cache.");
        File translation=files.pack(ModFiles.CODES.indexOf('U'));
        RegionalLanguage.prepare(host,reader,region,translation,mod,russian);
        boolean europe=region.equals("Europe");
        if (europe || (russian && region.equals("Japan"))) {
            String layer=hd?"Textures-HD":"Textures";
            File textures=new File(root,"textures");
            ModFiles.copyTree(new File(translation,layer),textures);
            File roles=new File(translation,"Credits/"+region+".ru");
            boolean supported=false;
            if (roles.isFile() && roles.length()>60 && roles.length()<=8192) {
                try (DataInputStream table=new DataInputStream(new FileInputStream(roles))) {
                    byte[] header=("SSCR1 "+region+"\n").getBytes(java.nio.charset.StandardCharsets.US_ASCII);
                    byte[] actual=new byte[header.length];
                    table.readFully(actual);
                    supported=java.util.Arrays.equals(header,actual);
                }
            }
            if (supported)
                java.nio.file.Files.copy(roles.toPath(),new File(root,"Staff.ru").toPath());
            else
                java.nio.file.Files.deleteIfExists(new File(textures,"256x256_vq1555mm_73fe43cb5f8c8fe8.png").toPath());
            if (europe) host.copyAssetFile("Europe/Language/MESRUS.BIN",new File(root,"MESRUS.BIN"));
            if (europe || hd) menuTextures((europe?"Europe/":"")+"Language/"+layer,textures);
        }
        return root;
    }

    private File commonDisc(File image, String region, DiscReader reader) throws IOException {
        try (InputStream patch=host.getAssets().open("Compatibility/"+region+".sscompat")) {
            return DiscCompatibility.prepare(host.getNoBackupFilesDir(),image,region,reader,patch);
        }
    }

    void launch(Intent lobby) {
        String code=selection();
        String region=host.region();
        File save=MainActivity.sSave;
        File image=MainActivity.sDisc;
        boolean online=lobby!=null;
        boolean common=!"USA".equals(region) && (online || gameplay(code));
        AlertDialog progress=host.showProgress(R.string.mods_title,
                common ? R.string.preparing_common : R.string.preparing_mods);
        new Thread(()->{
            try(DiscReader source=new DiscReader(image)) {
                if (!source.region().equals(region)) throw new IOException("The selected disc has changed.");
                File disc=common ? commonDisc(image,region,source) : image;
                String client=common ? "USA" : region;
                boolean usa=client.equals("USA");
                boolean ru=code.contains("U") && (online || SaveSlots.russian(save,client));
                String enabled=ru ? code : code.replace("U","");
                File root=host.getCacheDir();
                boolean modded=usa && !enabled.isEmpty() && !enabled.equals("H");
                if (modded) {
                    try (InputStream start=host.getAssets().open("START.BIN")) {
                        root=files.mount(enabled,start);
                    }
                }
                if (usa && ru && code.contains("H") && !online)
                    menuTextures("Language/Textures-HD",new File(root,"Layers"));
                File config=MainActivity.sConfig;
                if (!usa || gameplay(code) || (online && modded)) {
                    String path=(usa ? "NativeVS" : region)+"/sonicshuffle.toml";
                    config=new File(MainActivity.sData,path);
                    host.copyAssetFile(path,config);
                }
                Intent game=host.gameIntent(lobby,disc,config).putExtra("mods",enabled)
                        .putExtra("root",root.getAbsolutePath()).putExtra("common",common);
                if (online && modded) {
                    File binary=new File(host.getApplicationInfo().nativeLibraryDir,"libstation.so");
                    game.putExtra("signature",new OnlinePacks().key(binary,config,root,enabled));
                } else if (!online && code.contains("U")) {
                    try (DiscReader converted=common ? new DiscReader(disc) : null) {
                        File menu=language(common ? converted : source,client,code.contains("H"),ru);
                        game.putExtra("language",menu.getAbsolutePath());
                    }
                }
                host.finishProgress(progress, () -> {
                    if (online) host.startActivity(game);
                    else if((code.contains("S") || code.contains("M")) && new File(MainActivity.sSave+".resume").isFile())
                        new AlertDialog.Builder(host).setTitle("Unfinished VS match")
                            .setMessage("Starting a new match can replace this checkpoint.")
                            .setPositiveButton("Continue",(d,w)->host.startActivityForResult(game.putExtra("resume",true),MainActivity.LANGUAGE_REQUEST))
                            .setNeutralButton("New game",(d,w)->host.startActivityForResult(game.putExtra("replace",true),MainActivity.LANGUAGE_REQUEST))
                            .setNegativeButton("Cancel",null).show();
                    else host.startActivityForResult(game,MainActivity.LANGUAGE_REQUEST);
                });
            } catch(IOException | RuntimeException e) {
                android.util.Log.e("SonicShuffle", "Could not mount the selected mods", e);
                host.finishProgress(progress, () -> {
                    Toast.makeText(host,e.getMessage(),Toast.LENGTH_LONG).show();
                });
            }
        },"mount-mods").start();
    }
}
