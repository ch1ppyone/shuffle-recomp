package dev.ch1ppy.sonicshuffle;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.BufferedReader;
import java.util.Locale;

/**
 * Launcher and first-run setup.
 *
 * The native runtime reads the boot file and overlays from the selected disc.
 * A separate config directory prevents older builds' loose files overriding that disc.
 */
public class MainActivity extends Activity {
    private static final String TAG = "SonicShuffle";
    static final String CONFIG_DIR = "regional";
    private static final int PICK_DISC = 100;
    static final String PREFS = "sonicshuffle";

    static File sBase;
    static File sConfig;
    static File sDisc;
    static File sSave;
    static File sLogo;
    private final Button[] slots = new Button[3];
    static File sData;


    private File isoDir;
    private File savesDir;
    private SharedPreferences prefs;
    private TextView status;
    private Button play;
    private AlertDialog progress;
    private boolean resumed;
    private Runnable pendingResult;
    private Mods mods;
    private Button modsButton;
    private Button online;
    private String region;
    private String checkedDisc;
    private boolean supportsOnline;
    static final int LANGUAGE_REQUEST = 102;

    String region() { return region; }

    private File activeSaves() {
        File local=region==null || region.equals("USA") ? savesDir : new File(savesDir,region);
        return mods==null ? local : mods.saves(local);
    }

    // Detect copied images and legacy installations too. Never infer the region from the filename.
    private void checkDisc(File disc, String key) {
        region = null;
        checkedDisc = key;
        new Thread(() -> {
            try (DiscReader reader = new DiscReader(disc)) {
                String detected = reader.region();
                if (!"USA".equals(detected) && (mods==null || !new File(getApplicationInfo().nativeLibraryDir,
                        "lib" + detected.toLowerCase(Locale.ROOT) + ".so").isFile()))
                    throw new IOException("Missing " + detected + " game client.");
                String[] patches=getAssets().list("Compatibility");
                boolean canJoin="USA".equals(detected) || (patches!=null &&
                        java.util.Arrays.asList(patches).contains(detected+".sscompat"));
                runOnUiThread(() -> {
                    if (!key.equals(checkedDisc) || isDestroyed()) return;
                    region = detected;
                    supportsOnline = canJoin;
                    refreshStatus();
                });
            } catch (IOException | RuntimeException e) {
                runOnUiThread(() -> {
                    if (!key.equals(checkedDisc) || isDestroyed()) return;
                    status.setText(e.getMessage());
                    if (resumed) showDiscError(e.getMessage());
                });
            }
        }, "check-disc").start();
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        sBase = getExternalFilesDir(null);
        if (sBase == null) sBase = getFilesDir();
        sData = new File(sBase, CONFIG_DIR);
        isoDir = new File(sBase, "iso");
        savesDir = new File(sBase, "saves");
        //noinspection ResultOfMethodCallIgnored
        isoDir.mkdirs();
        //noinspection ResultOfMethodCallIgnored
        savesDir.mkdirs();

        try { SaveSlots.migrate(savesDir); }
        catch (IOException e) { Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show(); }
        sConfig = new File(sData, "game/sonicshuffle.toml");

        // The regional launch path also handles an unmodified disc without libstation.
        try {mods=new Mods(this,prefs,this::refreshStatus);}
        catch(IOException e) {Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show();}
        showLauncher();
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (status != null) refreshStatus();
        Runnable result = pendingResult;
        pendingResult = null;
        if (result != null && !isFinishing()) result.run();
    }

    @Override protected void onPause() {
        resumed = false;
        super.onPause();
    }

    @Override protected void onDestroy() {
        if (progress != null) progress.dismiss();
        progress = null;
        pendingResult = null;
        super.onDestroy();
    }

    AlertDialog showProgress(int title, int message) {
        AlertDialog.Builder dialog = new AlertDialog.Builder(this)
                .setMessage(message).setCancelable(false);
        if (title != 0) dialog.setTitle(title);
        ProgressBar spinner = new ProgressBar(dialog.getContext());
        spinner.setIndeterminate(true);
        spinner.setPadding(0, 0, 0, dp(16));
        progress = dialog.setView(spinner).show();
        return progress;
    }

    void finishProgress(AlertDialog dialog, Runnable result) {
        runOnUiThread(() -> {
            if (progress != dialog) return;
            dialog.dismiss();
            progress = null;
            if (isFinishing() || isDestroyed()) return;
            // A background import may finish while another app is in front.
            if (resumed) result.run();
            else pendingResult = result;
        });
    }

    private boolean bundledDataReady() {
        return prefs.getInt("dataVersion", -1) == BuildConfig.VERSION_CODE
                && sConfig.isFile() && sConfig.length()>0;
    }

    private void extractBundledData(Runnable onReady) {
        AlertDialog dialog = showProgress(0, R.string.extracting_data);
        new Thread(() -> {
            String error = null;
            try {
                // Retry writing the config after an interrupted install.
                prefs.edit().remove("dataVersion").apply();
                extractBundledFiles();
                prefs.edit().putInt("dataVersion", BuildConfig.VERSION_CODE).apply();
            } catch (IOException e) {
                Log.e(TAG, "asset extraction failed", e);
                error = e.toString();
            }
            final String message = error;
            finishProgress(dialog, () -> {
                if (message != null) {
                    new AlertDialog.Builder(this)
                            .setTitle("Error")
                            .setMessage("Could not extract game data: " + message)
                            .setPositiveButton("Close", (d, w) -> finish())
                            .show();
                } else {
                    refreshStatus();
                    if (bundledDataReady()) onReady.run();
                    else Toast.makeText(this,"Missing game data after extraction.",Toast.LENGTH_LONG).show();
                }
            });
        }, "extract-assets").start();
    }

    private void extractBundledFiles() throws IOException {
        try (BufferedReader manifest = new BufferedReader(new InputStreamReader(
                getAssets().open("data-manifest.txt")))) {
            String relativePath;
            while ((relativePath = manifest.readLine()) != null) {
                if (relativePath.isEmpty()) continue;
                copyAssetFile("data/" + relativePath, new File(sData, relativePath));
            }
        }
    }

    void copyAssetFile(String assetPath, File target) throws IOException {
        File parent = target.getParentFile();
        if (parent != null) //noinspection ResultOfMethodCallIgnored
            parent.mkdirs();
        try (InputStream in = getAssets().open(assetPath);
             FileOutputStream out = new FileOutputStream(target)) {
            byte[] buffer = new byte[1 << 16];
            int n;
            while ((n = in.read(buffer)) > 0) out.write(buffer, 0, n);
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void showLauncher() {
        LinearLayout shell = new LinearLayout(this);
        shell.setGravity(Gravity.CENTER_VERTICAL);
        shell.setBackground(new android.graphics.drawable.GradientDrawable(
            android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
            new int[]{0xff183c69,0xff081733}));
        shell.setPadding(dp(18),dp(10),dp(18),dp(10));
        android.widget.ImageView logo = new android.widget.ImageView(this);
        try (InputStream input=getResources().openRawResource(R.raw.shuffle_logo)) {
            logo.setImageBitmap(android.graphics.BitmapFactory.decodeStream(input));
        } catch (IOException e) { Log.w(TAG,"Cannot display logo",e); }
        logo.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        LinearLayout left=new LinearLayout(this);
        left.setOrientation(LinearLayout.VERTICAL);
        left.setGravity(Gravity.CENTER);
        shell.addView(left, new LinearLayout.LayoutParams(0,-1,0.38f));
        left.addView(logo,new LinearLayout.LayoutParams(-1,0,1));
        Button settings=new Button(this);
        settings.setText(R.string.settings);
        settings.setTextColor(0xff081733);
        settings.setAllCaps(false);
        settings.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff78eaff));
        settings.setOnClickListener(v -> new LauncherSettings(this,prefs));
        left.addView(settings,-1,dp(48));
        left.setPadding(0,0,0,dp(24));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        shell.addView(scroll,new LinearLayout.LayoutParams(0,-1,0.62f));
        // Stack the launcher panels in a narrow window without recreating the running activity.
        shell.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob) -> {
            boolean narrow = r-l < b-t;
            int orientation = narrow ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL;
            if (shell.getOrientation() == orientation) return;
            shell.setOrientation(orientation);
            left.setLayoutParams(narrow ? new LinearLayout.LayoutParams(-1,0,.32f)
                                        : new LinearLayout.LayoutParams(0,-1,.38f));
            scroll.setLayoutParams(narrow ? new LinearLayout.LayoutParams(-1,0,.68f)
                                          : new LinearLayout.LayoutParams(0,-1,.62f));
        });
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_VERTICAL);
        root.setPadding(dp(18),dp(6),dp(18),dp(6));
        scroll.addView(root);
        LinearLayout row = new LinearLayout(this);
        for (int i=0;i<3;i++) {
            final int slot=i+1;
            Button button = slots[i] = new Button(this);
            button.setAllCaps(false);
            button.setTextSize(13);
            button.setOnClickListener(v -> {
                prefs.edit().putInt("slot",slot).apply();
                refreshStatus();
            });
            LinearLayout.LayoutParams cell = new LinearLayout.LayoutParams(0,dp(64),1);
            cell.setMargins(dp(2),dp(2),dp(2),dp(2));
            row.addView(button,cell);
        }
        root.addView(row);
        android.widget.CheckBox logoOption = new android.widget.CheckBox(this);
        logoOption.setText(R.string.recompiled_logo);
        logoOption.setTextColor(0xffd0e0f6);
        logoOption.setChecked(prefs.getBoolean("recompiledLogo",true));
        logoOption.setOnCheckedChangeListener((button, checked) ->
                prefs.edit().putBoolean("recompiledLogo",checked).apply());
        root.addView(logoOption);
        if(mods!=null && mods.available) {
            modsButton=new Button(this);
            modsButton.setAllCaps(false);
            modsButton.setOnClickListener(v->mods.show());
            modsButton.setTextColor(0xff081733);
            modsButton.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff78eaff));
            left.addView(modsButton,1,new LinearLayout.LayoutParams(-1,dp(48)));
        }

        status = new TextView(this);
        status.setTextColor(Color.rgb(210, 220, 240));
        status.setTextSize(13);
        status.setPadding(0, dp(14), 0, dp(14));
        root.addView(status);

        play = new Button(this);
        play.setText(R.string.launch_game);
        play.setTextSize(18);
        play.setAllCaps(false);
        play.setTextColor(0xff081733);
        play.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xffffca42));
        play.setOnClickListener(v -> startGame());
        LinearLayout.LayoutParams playParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        playParams.bottomMargin = dp(2);
        root.addView(play, playParams);
        online = new Button(this);
        online.setText(R.string.join_room);
        online.setAllCaps(false);
        online.setTextColor(0xff081733);
        online.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff69ebff));
        online.setOnClickListener(v -> joinRoom());


        Button pick = new Button(this);
        pick.setText(R.string.select_disc);
        pick.setAllCaps(false);
        pick.setTextColor(0xffffce52);
        pick.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff203d65));
        pick.setOnClickListener(v -> pickDisc());
        LinearLayout.LayoutParams pickParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pickParams.topMargin = dp(2);
        root.addView(pick, pickParams);
        root.addView(online,new LinearLayout.LayoutParams(-1,-2));

        TextView hint = new TextView(this);
        hint.setText(R.string.disc_hint);
        hint.setTextColor(Color.rgb(130, 150, 180));
        hint.setTextSize(11);
        hint.setPadding(0, dp(18), 0, 0);
        hint.setTextIsSelectable(true);
        root.addView(hint);

        setContentView(shell);
        refreshStatus();
    }

    private void refreshStatus() {
        if (status == null || play == null) return;
        File disc = findDisc();
        if (disc == null) {
            checkedDisc = region = null;
        } else {
            String key = disc.getAbsolutePath() + ":" + disc.length() + ":" + disc.lastModified();
            if (!key.equals(checkedDisc)) {
                status.setText(R.string.importing_disc);
                checkDisc(disc, key);
            }
        }
        online.setEnabled(disc!=null && region!=null && supportsOnline);
        File directory=activeSaves();
        if(modsButton!=null) {
            int count=mods.selection().replace("H","").length();
            modsButton.setText(count > 0 ? getString(R.string.mods_enabled, count)
                    : getString(R.string.mods_import));
        }
        for (int i=0;i<3;i++) {
            boolean active = i+1 == prefs.getInt("slot",1);
            boolean filled = new File(directory,"Slot-"+(i+1)+".sav").isFile();
            slots[i].setText(getString(filled ? R.string.slot_saved : R.string.slot_new, i + 1));
            slots[i].setTextColor(active ? 0xffffce52 : 0xffd0e0f6);
            slots[i].setBackgroundTintList(android.content.res.ColorStateList.valueOf(
                active ? 0xff305687 : 0xff192f51));
        }
        if (disc == null) {
            status.setText(R.string.disc_missing);
            play.setEnabled(false);
        } else if (region == null) {
            play.setEnabled(false);
        } else if (!bundledDataReady()) {
            status.setText(getString(R.string.disc_prepare, region + " · " + disc.getName()));
            play.setEnabled(true);
        } else {
            status.setText(getString(R.string.disc_ready, region + " · " + disc.getName()));
            play.setEnabled(true);
        }
    }

    private EditText field(LinearLayout form, String label, String value) {
        EditText field = new EditText(this);
        field.setHint(label);
        field.setText(value);
        field.setSingleLine(true);
        field.setInputType(android.text.InputType.TYPE_CLASS_TEXT |
                android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        form.addView(field);
        return field;
    }

    private void joinRoom() {
        if (findDisc() == null) {
            pickDisc();
            return;
        }
        if (!bundledDataReady()) {
            extractBundledData(this::joinRoom);
            return;
        }
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(22),0,dp(22),0);
        EditText code = field(form,"Room code","");
        EditText name = field(form,"Nickname",prefs.getString("nickname","Android"));
        EditText server = field(form,"Server (wss:// or LAN ws://)",prefs.getString("relay",""));
        String active=mods==null ? "" : mods.selection();
        TextView info=new TextView(this);
        info.setText(active.isEmpty() ? "Original game" : "Enabled mods: "+mods.names(active)+"\nAll players must have the same mods.");
        form.addView(info);
        new AlertDialog.Builder(this).setTitle("Join a new Versus match").setView(form)
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Join & Ready",(d,w) -> {
                String address=server.getText().toString().trim();
                String nick=name.getText().toString().trim();
                String room=code.getText().toString().trim().toUpperCase(Locale.ROOT);
                try {
                    Crossplay.validate(address,room,nick);
                } catch (IllegalArgumentException ex) {
                    Toast.makeText(this,ex.getMessage(),Toast.LENGTH_LONG).show();
                    return;
                }
                prefs.edit().putString("relay",address).putString("nickname",nick).apply();
                startGame(new Intent(this,RoomActivity.class).putExtra("address",address)
                        .putExtra("nickname",nick).putExtra("room",room));
            }).show();
    }

    private void startGame() { startGame(null); }

    private void startGame(Intent lobby) {
        if (progress != null || isFinishing() || isDestroyed()) return;
        File disc = findDisc();
        if (disc == null) {
            pickDisc();
            return;
        }
        if (!bundledDataReady()) {
            extractBundledData(() -> startGame(lobby));
            return;
        }
        sDisc = disc;
        try {
            int slot=prefs.getInt("slot",1);
            if (lobby!=null) {
                sSave=new File(getCacheDir(),"Online.sav");
                java.nio.file.Files.deleteIfExists(sSave.toPath());
            } else {
                File active=activeSaves();
                java.nio.file.Files.createDirectories(active.toPath());
                if (slot==1 && active.equals(savesDir)) SaveSlots.migrate(savesDir);
                sSave = SaveSlots.prepare(active,slot);
            }
            copyAssetFile("Prompts.png",new File(sBase,"Prompts.png"));
            copyAssetFile("english-font.png",new File(sData,"english-font.png"));
            sLogo = null;
            if (prefs.getBoolean("recompiledLogo",true)) {
                File png = new File(sData,"wordmark.png");
                try (InputStream input = getResources().openRawResource(R.raw.shuffle_logo)) {
                    java.nio.file.Files.copy(input, png.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                    sLogo = png;
                } catch (IOException e) {
                    Log.w(TAG,"Using original title logo",e);
                }
            }
        } catch (IOException e) {
            Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show();
            return;
        }

        if (mods!=null && (!"USA".equals(region) || !mods.selection().isEmpty())) {
            mods.launch(lobby);
        } else if (lobby!=null) {
            startActivity(gameIntent(lobby,disc,sConfig).putExtra("mods","").putExtra("root",getCacheDir().getAbsolutePath()));
        } else startActivity(new Intent(this, GameActivity.class));
    }

    Intent gameIntent(Intent lobby, File disc, File config) {
        Intent game=lobby==null ? new Intent(this,ModActivity.class) : lobby;
        return game.putExtra("save",sSave.getAbsolutePath()).putExtra("disc",disc.getAbsolutePath())
                .putExtra("base",sBase.getAbsolutePath()).putExtra("config",config.getAbsolutePath())
                .putExtra("region",region).putExtra("logo",sLogo!=null);
    }

    private File findDisc() {
        String selected=prefs.getString("disc_name","");
        File preferred=new File(isoDir,selected);
        if(preferred.isFile() && DiscImport.image(selected)) return preferred;
        File[] files=isoDir.listFiles();
        if(files!=null) for(File f:files)
            if(f.isFile() && DiscImport.image(f.getName())) return f;
        return null;
    }

    private void pickDisc() {
        Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
        startActivityForResult(intent,PICK_DISC);
    }

    @Override protected void onActivityResult(int requestCode,int resultCode,Intent data) {
        super.onActivityResult(requestCode,resultCode,data);
        if (progress != null || isFinishing() || isDestroyed()) return;
        if (requestCode == LANGUAGE_REQUEST && (resultCode == 78 || resultCode == 79)
                && sSave != null && sDisc != null && sDisc.equals(findDisc()) && region != null) {
            try {
                SaveSlots.language(sSave, resultCode == 79);
                // SDL caches state until the previous client process has actually exited.
                AlertDialog dialog=showProgress(R.string.mods_title,R.string.preparing_mods);
                Runnable reload=() -> finishProgress(dialog,this::startGame);
                android.os.IBinder client=data==null || data.getExtras()==null ? null : data.getExtras().getBinder("client");
                if (client==null) reload.run();
                else try {
                    client.linkToDeath(reload::run,0);
                } catch (android.os.RemoteException exited) {
                    reload.run();
                }
            } catch (IOException e) {
                Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show();
            }
            return;
        }
        if(requestCode==Mods.PICK_ZIP && mods!=null && resultCode==RESULT_OK && data!=null && data.getData()!=null) {
            mods.install(data.getData());
            return;
        }
        if(requestCode!=PICK_DISC || resultCode!=RESULT_OK || data==null) return;
        android.content.ClipData items=data.getClipData();
        java.util.Map<String,Uri> files=new java.util.LinkedHashMap<>();
        for(int i=0;i<(items==null?1:items.getItemCount());i++){
            Uri uri=items==null?data.getData():items.getItemAt(i).getUri();
            if(uri==null) return;
            if(files.put(displayName(uri),uri)!=null){
                showDiscError(getString(R.string.disc_duplicate_track));
                return;
            }
        }
        AlertDialog dialog = showProgress(0, R.string.importing_disc);
        new Thread(()->{
            try {
                File image=DiscImport.copy(getContentResolver(),isoDir,files);
                prefs.edit().putString("disc_name",image.getParentFile().getName()+"/"+image.getName()).apply();
                finishProgress(dialog, this::refreshStatus);
            } catch(IOException | RuntimeException e) {
                finishProgress(dialog, () -> showDiscError(e.getMessage()));
            }
        },"import-disc").start();
    }

    private void showDiscError(String reason) {
        String message = getString(R.string.disc_missing);
        if (reason != null && !reason.isEmpty()) message = reason + "\n\n" + message;
        new AlertDialog.Builder(this)
                .setTitle(R.string.disc_import_error)
                .setMessage(message)
                .setNegativeButton(android.R.string.cancel, null)
                .setPositiveButton(R.string.disc_retry, (dialog, which) -> pickDisc())
                .show();
    }

    private String displayName(Uri uri) {
        try (Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (index >= 0) return cursor.getString(index);
            }
        } catch (Exception ignored) {
        }
        String path = uri.getLastPathSegment();
        if (path == null) return null;
        int slash = path.lastIndexOf('/');
        return slash >= 0 ? path.substring(slash + 1) : path;
    }
}
