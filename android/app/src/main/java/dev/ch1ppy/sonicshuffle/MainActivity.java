package dev.ch1ppy.sonicshuffle;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.ProgressDialog;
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

public class MainActivity extends Activity {
    private static final String TAG = "SonicShuffle";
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
    SharedPreferences prefs;
    private TextView status;
    private Button play;
    private boolean extracting;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        sBase = getExternalFilesDir(null);
        if (sBase == null) sBase = getFilesDir();
        sData = new File(sBase, "data");
        isoDir = new File(sBase, "iso");
        savesDir = new File(sBase, "saves");
        //noinspection ResultOfMethodCallIgnored
        isoDir.mkdirs();
        //noinspection ResultOfMethodCallIgnored
        savesDir.mkdirs();

        try { SaveSlots.migrate(savesDir); }
        catch (IOException e) { Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show(); }
        sConfig = new File(sData, "native/sonicshuffle.toml");

        // Show the launcher immediately. The user must be able to choose an image before the
        // first game-data extraction; extraction is started only when Launch Game is pressed.
        showLauncher();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (status != null) refreshStatus();
    }

    private void extractBundledData() {
        extracting = true;
        ProgressDialog dialog = new ProgressDialog(this);
        dialog.setMessage("Preparing game settings…");
        dialog.setCancelable(false);
        dialog.show();
        new Thread(() -> {
            String error = null;
            try {
                extractBundledFiles();
            } catch (IOException e) {
                Log.e(TAG, "asset extraction failed", e);
                error = e.getMessage();
            }
            final String message = error;
            runOnUiThread(() -> {
                dialog.dismiss();
                extracting = false;
                if (message != null) {
                    new AlertDialog.Builder(this)
                            .setTitle("Error")
                            .setMessage("Could not extract game data: " + message)
                            .setPositiveButton("Close", (d, w) -> finish())
                            .show();
                } else {
                    showLauncher();
                }
            });
        }, "extract-assets").start();
    }

    private void extractBundledFiles() throws IOException {
        copyAssetFile("sonicshuffle.toml",sConfig);
    }

    private void copyAssetFile(String assetPath, File target) throws IOException {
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
        logo.setImageResource(R.drawable.shuffle_logo);
        logo.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        LinearLayout left=new LinearLayout(this);
        left.setOrientation(LinearLayout.VERTICAL);
        left.setGravity(Gravity.CENTER);
        shell.addView(left, new LinearLayout.LayoutParams(0,-1,0.38f));
        left.addView(logo,new LinearLayout.LayoutParams(-1,0,1));
        Button settings=new Button(this);
        settings.setText("Settings");
        settings.setTextColor(0xff081733);
        settings.setAllCaps(false);
        settings.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff78eaff));
        settings.setOnClickListener(v -> new LauncherSettings(this,prefs));
        left.addView(settings,-1,dp(48));
        left.setPadding(0,0,0,dp(24));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        shell.addView(scroll,new LinearLayout.LayoutParams(0,-1,0.62f));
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
        logoOption.setText("Recompiled logo");
        logoOption.setTextColor(0xffd0e0f6);
        logoOption.setChecked(prefs.getBoolean("recompiledLogo",true));
        logoOption.setOnCheckedChangeListener((button, checked) ->
                prefs.edit().putBoolean("recompiledLogo",checked).apply());
        root.addView(logoOption);

        status = new TextView(this);
        status.setTextColor(Color.rgb(210, 220, 240));
        status.setTextSize(13);
        status.setPadding(0, dp(14), 0, dp(14));
        root.addView(status);

        play = new Button(this);
        play.setText("Launch Game");
        play.setTextSize(18);
        play.setAllCaps(false);
        play.setTextColor(0xff081733);
        play.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xffffca42));
        play.setOnClickListener(v -> startGame());
        LinearLayout.LayoutParams playParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        playParams.bottomMargin = dp(18);
        root.addView(play, playParams);
        Button online = new Button(this);
        online.setText("Online Versus   •   Join Room");
        online.setAllCaps(false);
        online.setTextColor(0xff081733);
        online.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff69ebff));
        online.setOnClickListener(v -> joinRoom());
        root.addView(online, new LinearLayout.LayoutParams(-1,-2));

        Button pick = new Button(this);
        pick.setText("Select Disc   ·   CHD / GDI / CUE / CDI");
        pick.setAllCaps(false);
        pick.setTextColor(0xffffce52);
        pick.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff203d65));
        pick.setOnClickListener(v -> pickDisc());
        LinearLayout.LayoutParams pickParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pickParams.topMargin = dp(18);
        root.addView(pick, pickParams);

        TextView hint = new TextView(this);
        hint.setText("For GDI or CUE, select the sheet and all track files together.");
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
        for (int i=0;i<3;i++) {
            boolean active = i+1 == prefs.getInt("slot",1);
            boolean filled = new File(savesDir,"Slot-"+(i+1)+".sav").isFile();
            slots[i].setText("File "+(i+1)+"\n"+(filled ? "Saved" : "New"));
            slots[i].setTextColor(active ? 0xffffce52 : 0xffd0e0f6);
            slots[i].setBackgroundTintList(android.content.res.ColorStateList.valueOf(
                active ? 0xff305687 : 0xff192f51));
        }
        File disc = findDisc();
        if (disc == null) {
            status.setText("No game image selected.\nSelect your game image to continue.");
            play.setEnabled(false);
        } else if (!sConfig.isFile()) {
            status.setText("Game image: " + disc.getName() + "\nReady to prepare on launch.");
            play.setEnabled(true);
        } else {
            status.setText("Game image: " + disc.getName() + "\nReady to play.");
            play.setEnabled(true);
        }
    }

    static volatile Crossplay session;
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
        if (findDisc()==null || !sConfig.isFile()) {
            startGame();
            return;
        }
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(22),0,dp(22),0);
        EditText code = field(form,"Room code","");
        EditText name = field(form,"Nickname",prefs.getString("nickname","Android"));
        EditText server = field(form,"Server (wss:// or LAN ws://)",prefs.getString("relay",""));
        new AlertDialog.Builder(this).setTitle("Join a new Versus match").setView(form)
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Join & Ready",(d,w) -> {
                String address=server.getText().toString().trim();
                String nick=name.getText().toString().trim();
                AlertDialog waiting = new AlertDialog.Builder(this).setTitle("Online Versus")
                        .setMessage("Connecting…").setNegativeButton("Leave", (a,b)->a.cancel()).create();
                waiting.setOnCancelListener(a -> {
                    if (session!=null) session.stop("Left room");
                    session=null;
                });
                try {
                    session=new Crossplay(address,code.getText().toString().trim().toUpperCase(Locale.ROOT),
                        nick,new Crossplay.Lobby() {
                            public void status(String msg) {
                                runOnUiThread(() -> waiting.setMessage(msg));
                            }
                            public void launch() {
                                runOnUiThread(() -> {
                                    if (!waiting.isShowing() || isFinishing() || session==null) return;
                                    waiting.dismiss();
                                    startGame();
                                });
                            }
                        });
                    prefs.edit().putString("relay",address).putString("nickname",nick).apply();
                    waiting.show();
                } catch (IllegalArgumentException ex) {
                    Toast.makeText(this,ex.getMessage(),Toast.LENGTH_LONG).show();
                }
            }).show();
    }

    private void startGame() {
        File disc = findDisc();
        if (disc == null) {
            pickDisc();
            return;
        }
        if (!sConfig.isFile()) {
            if (!extracting) extractBundledData();
            return;
        }
        sDisc = disc;
        try {
            int slot=prefs.getInt("slot",1);
            if (session!=null) {
                sSave=new File(getCacheDir(),"Online.sav");
                java.nio.file.Files.deleteIfExists(sSave.toPath());
            } else {
                if (slot==1) SaveSlots.migrate(savesDir);
                sSave = SaveSlots.prepare(savesDir,slot);
            }
            copyAssetFile("Prompts.png",new File(sBase,"Prompts.png"));
            copyAssetFile("english-font.png",new File(sData,"english-font.png"));
            sLogo = null;
            if (prefs.getBoolean("recompiledLogo",true)) {
                File png = new File(sData,"wordmark.png");
                try (InputStream input = getResources().openRawResource(R.drawable.shuffle_logo)) {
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

        startActivity(new Intent(this, GameActivity.class));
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
        if(requestCode==HdPack.PICK && resultCode==RESULT_OK && data!=null) {
            HdPack.install(this, data);
            return;
        }
        if(requestCode!=PICK_DISC || resultCode!=RESULT_OK || data==null) return;
        android.content.ClipData items=data.getClipData();
        java.util.Map<String,Uri> files=new java.util.LinkedHashMap<>();
        for(int i=0;i<(items==null?1:items.getItemCount());i++){
            Uri uri=items==null?data.getData():items.getItemAt(i).getUri();
            if(uri==null) return;
            if(files.put(displayName(uri),uri)!=null){
                Toast.makeText(this,"Duplicate track name",Toast.LENGTH_LONG).show();
                return;
            }
        }
        ProgressDialog dialog=new ProgressDialog(this);
        dialog.setMessage("Importing disc and checking tracks…");
        dialog.setCancelable(false);
        dialog.show();
        new Thread(()->{
            try {
                File image=DiscImport.copy(getContentResolver(),isoDir,files);
                prefs.edit().putString("disc_name",image.getParentFile().getName()+"/"+image.getName()).apply();
                runOnUiThread(this::refreshStatus);
            } catch(IOException | RuntimeException e) {
                runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());
            } finally { runOnUiThread(dialog::dismiss); }
        },"import-disc").start();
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
