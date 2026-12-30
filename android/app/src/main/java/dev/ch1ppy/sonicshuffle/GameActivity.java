package dev.ch1ppy.sonicshuffle;

import android.os.Build;
import android.os.Bundle;
import android.view.WindowManager;
import android.widget.RelativeLayout;

import org.libsdl.app.SDLActivity;

import java.util.ArrayList;
import java.util.List;

/** The SDL host for the game. MainActivity has already prepared the data and chosen a disc. */
public class GameActivity extends SDLActivity {
    private android.content.SharedPreferences prefs;
    private int aspect, scale;
    private TouchOverlay overlay;
    private boolean hasGamepad;
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        prefs=getSharedPreferences(MainActivity.PREFS,MODE_PRIVATE);
        aspect=prefs.getInt("aspect",0);
        scale=1+prefs.getInt("scale",0);
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setSystemBars(true);
        if (mLayout == null || mSurface == null) return;
        mLayout.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob) -> {
            if (r-l != or-ol || b-t != ob-ot) configureSurfaceScale();
        });
        updateControls();
    }

    // SDL reports only controllers it successfully opened, including on initial startup.
    public void onGamepadPresence(boolean connected) {
        runOnUiThread(() -> {
            if (isFinishing() || isDestroyed() || hasGamepad == connected) return;
            hasGamepad = connected;
            updateControls();
        });
    }

    private void updateControls() {
        boolean show = !hasGamepad && prefs.getBoolean("touch",true);
        if (show && overlay == null) {
            overlay = new TouchOverlay(this,aspect==0);
            overlay.setAlpha(prefs.getInt("opacity",100)/100f);
            mLayout.addView(overlay, new RelativeLayout.LayoutParams(
                    RelativeLayout.LayoutParams.MATCH_PARENT, RelativeLayout.LayoutParams.MATCH_PARENT));
        } else if (!show && overlay != null) {
            // Detaching releases held touch buttons. A new overlay owns future touches.
            mLayout.removeView(overlay);
            overlay = null;
        }
        configureSurfaceScale();
    }

    private void configureSurfaceScale() {
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        int screenW = mLayout.getWidth() > 0 ? mLayout.getWidth() : dm.widthPixels;
        int screenH = mLayout.getHeight() > 0 ? mLayout.getHeight() : dm.heightPixels;
        int units=aspect==0?12:aspect==2?21:16;
        int viewH = Math.min(screenH, screenW * 9 / units);
        if (aspect==0 && overlay != null)
            viewH = Math.min(viewH, TouchOverlay.gameWidth(screenW,screenH)*3/4);
        int viewW = viewH * units / 9;
        RelativeLayout.LayoutParams lp = new RelativeLayout.LayoutParams(viewW, viewH);
        lp.addRule(RelativeLayout.CENTER_IN_PARENT);
        if (mSurface.getLayoutParams().width != viewW || mSurface.getLayoutParams().height != viewH)
            mSurface.setLayoutParams(lp);
        boolean emulator = Build.FINGERPRINT.contains("generic")
                || Build.FINGERPRINT.contains("emulator")
                || Build.MODEL.contains("sdk_gphone")
                || Build.MODEL.contains("Emulator")
                || Build.HARDWARE.contains("ranchu");
        // Let the Android compositor scale the 1× picture directly to the display.
        int height=emulator ? 477 : Math.min(screenH,480*scale);
        mSurface.getHolder().setFixedSize(height*units/9,height);
        // The opaque window behind the surface is what shows in the pillarboxes.
        getWindow().getDecorView().setBackgroundColor(android.graphics.Color.BLACK);
    }

    @Override
    public void setOrientationBis(int w, int h, boolean resizable, String hint) {
        // Keep the user's orientation. The layout listener fits the surface after rotation.
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        // SDLMain/immersive can lose the flags when the system bars appear; re-apply on focus.
        if (hasFocus) setSystemBars(true);
    }

    @Override protected void main() {
        // After process death the room socket and launcher paths are gone.
        if (MainActivity.sConfig == null) {
            startActivity(new android.content.Intent(this, MainActivity.class)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP));
            return;
        }
        super.main();
    }

    public long[] exchangeFrame(int frame,long bits,long hash) {
        Crossplay match = RoomActivity.session;
        return match==null ? null : match.exchange(frame,bits,hash);
    }

    @Override protected void onDestroy() {
        Crossplay match = RoomActivity.session;
        RoomActivity.session=null;
        if (match!=null) {
            match.stop("Game closed");
            for (String key : new String[]{"SS_LAUNCHER","SS_ONLINE_PLAYERS","SS_LOCAL_PORT",
                    "SS_SKIP_BOOT","SS_DEBUG_MENU","SS_QUICK_FRAMES","DREAM_NO_INTERPOLATE"}) {
                try { android.system.Os.unsetenv(key); }
                catch (android.system.ErrnoException e) { android.util.Log.w("ShuffleNet",key,e); }
            }
        }
        super.onDestroy();
    }

    private void option(String key,boolean enabled,String value) {
        if(enabled) nativeSetenv(key,value);
        else try { android.system.Os.unsetenv(key); }
        catch(android.system.ErrnoException e) { android.util.Log.w("Shuffle",key,e); }
    }

    @Override
    protected String[] getArguments() {
        nativeSetenv("SDL_ANDROID_ALLOW_RECREATE_ACTIVITY","1");
        boolean usa=getIntent().getBooleanExtra("common",false) || "USA".equals(getIntent().getStringExtra("region"))
                || !getIntent().hasExtra("region");
        List<String> args = new ArrayList<>();
        args.add("--config");
        args.add(MainActivity.sConfig.getAbsolutePath());
        if (MainActivity.sDisc != null) {
            args.add("--disc");
            args.add(MainActivity.sDisc.getAbsolutePath());
        }
        if (MainActivity.sSave != null) {
            nativeSetenv("SS_ORIGINAL","1");
            nativeSetenv("SS_TITLE_LOGO", MainActivity.sLogo == null ? "" : MainActivity.sLogo.getAbsolutePath());
            String englishFont = new java.io.File(MainActivity.sData, "english-font.png").getAbsolutePath();
            option("SS_SAVE_FONT", usa, englishFont);
            option("SS_EN_FONT",usa && System.getenv("SS_RU_DATA")==null && prefs.getBoolean("hdText",true),englishFont);
            args.add("--save-file");
            args.add(MainActivity.sSave.getAbsolutePath());
        }
        Crossplay match = RoomActivity.session;
        int af=1<<prefs.getInt("af",4), msaa=1<<prefs.getInt("msaa",0);
        boolean edges=prefs.getBoolean("edges",false);
        boolean smooth=match==null && prefs.getBoolean("smooth",false);
        boolean fast=match==null && scale==1 && af==1 && msaa==1 && !edges && !smooth;
        nativeSetenv("SS_LOW_POWER",fast?"1":"0");
        nativeSetenv("SS_AF",Integer.toString(af));
        nativeSetenv("SS_EDGE_AA",edges?"1":"0");
        option("SS_ORIGINAL_SHADOWS",!prefs.getBoolean("shadows",true),"1");
        option("SS_SKIP_BOOT",usa && (match!=null || prefs.getBoolean("skip",false)),"1");
        for(String channel:new String[]{"music","effects","voices"})
            nativeSetenv("SS_"+channel.toUpperCase(java.util.Locale.ROOT),Integer.toString(prefs.getInt(channel,100)));
        java.util.Collections.addAll(args,"--window","--scale",Integer.toString(scale),
                "--msaa",Integer.toString(msaa),
                "--volume",Integer.toString(prefs.getInt("master",100)),
                "--rumble",Integer.toString(prefs.getInt("rumble",100)));
        if(aspect!=0) args.add(aspect==1?"--wide-view":"--ultrawide");
        // Auto interpolation on displays above 60 Hz would prevent frame reuse.
        if(fast) java.util.Collections.addAll(args,"--set","fps=60");
        if(smooth) args.add("--smooth60");
        if (match!=null) {
            nativeSetenv("SS_LAUNCHER","1");
            nativeSetenv("SS_ONLINE_PLAYERS",Integer.toString(match.players));
            nativeSetenv("SS_LOCAL_PORT",Integer.toString(match.seat));
            nativeSetenv("SS_SKIP_BOOT","1");
            nativeSetenv("SS_DEBUG_MENU","1");
            nativeSetenv("SS_QUICK_FRAMES","1375");
            nativeSetenv("DREAM_NO_INTERPOLATE","1");
            java.util.Collections.addAll(args,"--rtc-seed","123456789","--unthrottled",
                    "--press","down@1000,down@1050,down@1100,down@1150,a@1350",
                    "--hide-until-frame","1550");
        }
        args.add("--android-base");
        args.add(MainActivity.sBase.getAbsolutePath());
        return args.toArray(new String[0]);
    }
}
