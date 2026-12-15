package dev.ch1ppy.sonicshuffle;

import android.app.ProgressDialog;
import android.content.Intent;
import android.net.Uri;
import android.widget.Toast;
import java.io.*;
import java.net.URL;
import java.nio.file.Files;
import java.security.*;
import java.util.*;
import java.util.zip.*;
import org.json.*;

final class HdPack {
    static final int PICK = 742;
    static final String BASE = "https://github.com/ch1ppyone/shuffle-recomp/releases/download/hd-4x-v1/";
    static File folder() { return new File(MainActivity.sBase,"HD-4x-v1"); }
    static void pick(MainActivity a) {
        a.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true), PICK);
    }
    static void install(MainActivity a, Intent input) {
        ProgressDialog d = new ProgressDialog(a);
        d.setCancelable(false);
        d.setMessage("Installing HD textures…");
        d.show();
        new Thread(() -> {
            String result = "HD textures ready for offline play";
            File stage = null;
            try {
                List<Uri> uris = new ArrayList<>();
                if(input!=null) {
                    if(input.getClipData()==null || input.getClipData().getItemCount()!=2)
                        throw new IOException("Select both HD ZIPs together");
                    for(int i=0;i<2;i++) uris.add(input.getClipData().getItemAt(i).getUri());
                }
                JSONArray parts;
                try(Scanner s=new Scanner(a.getAssets().open("hd.json"),"UTF-8")) {
                    parts=new JSONArray(s.useDelimiter("\\A").next());
                }
                stage=Files.createTempDirectory(MainActivity.sBase.toPath(),"hd-stage").toFile();
                byte[] buf=new byte[131072];
                Set<String> seen=new HashSet<>();
                for(int i=0;i<parts.length();i++) {
                    JSONObject part=parts.getJSONObject(i);
                    MessageDigest hash=MessageDigest.getInstance("SHA-256");
                    int count=0;
                    long total=0;
                    int index=i;
                    a.runOnUiThread(() -> d.setMessage("Installing HD textures · "+(index+1)+" / 2"));
                    try(InputStream raw=input==null ? new URL(BASE+part.getString("name")).openStream()
                                                      : a.getContentResolver().openInputStream(uris.get(i));
                        DigestInputStream stream=new DigestInputStream(new BufferedInputStream(raw),hash);
                        ZipInputStream z=new ZipInputStream(stream)) {
                        ZipEntry e;
                        while((e=z.getNextEntry())!=null) {
                            if(!e.getName().matches("[A-Za-z0-9_]+[.]png") || ++count>2893)
                                throw new IOException("Unexpected ZIP entry");
                            File f=new File(stage,e.getName());
                            if(!f.createNewFile()) throw new IOException("Duplicate texture");
                            try(OutputStream out=new FileOutputStream(f)) {
                                int n;
                                while((n=z.read(buf))!=-1) {
                                    if((total+=n)>1300000000L) throw new IOException("ZIP too large");
                                    out.write(buf,0,n);
                                }
                            }
                        }
                        while(stream.read(buf)!=-1) {}
                    }
                    String digest=String.format(Locale.ROOT,"%064x",new java.math.BigInteger(1,hash.digest()));
                    boolean valid=false;
                    for(int k=0;k<parts.length();k++) {
                        JSONObject check=parts.getJSONObject(k);
                        valid |= digest.equals(check.getString("sha256")) && count==check.getInt("count");
                    }
                    if(!valid || !seen.add(digest)) throw new IOException("HD ZIP verification failed");
                }
                if(!stage.renameTo(folder())) throw new IOException("Cannot install HD textures");
                a.prefs.edit().putBoolean("hdPack",true).apply();
            } catch(Exception e) {
                result="HD installation failed. "+e.getMessage();
            } finally {
                if(stage!=null && stage.exists()) {
                    File[] files=stage.listFiles();
                    if(files!=null) for(File f:files) f.delete();
                    stage.delete();
                }
            }
            String message=result;
            a.runOnUiThread(() -> {
                if(!a.isDestroyed()) d.dismiss();
                Toast.makeText(a,message,Toast.LENGTH_LONG).show();
            });
        }).start();
    }
}
