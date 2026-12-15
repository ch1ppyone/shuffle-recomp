package dev.ch1ppy.sonicshuffle;

import android.app.Dialog;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.*;
import java.util.ArrayList;
import java.util.List;

final class LauncherSettings {
    private static final int GOLD=0xffffcf48, CYAN=0xff76eaff, INK=0xff081733;
    private final MainActivity host;
    private final SharedPreferences prefs;
    private final LinearLayout body;
    private final List<TextView> tabs=new ArrayList<>();

    private int dp(int value) { return Math.round(value*host.getResources().getDisplayMetrics().density); }
    private GradientDrawable fill(int color) {
        GradientDrawable shape=new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(9));
        return shape;
    }
    private TextView label(String name, int size, int color) {
        TextView t=new TextView(host);
        t.setText(name);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setGravity(Gravity.CENTER_VERTICAL);
        return t;
    }
    private TextView action(String name) {
        TextView t=label(name,15,Color.WHITE);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(8),0,dp(8),0);
        t.setFocusable(true);
        return t;
    }
    LauncherSettings(MainActivity host, SharedPreferences prefs) {
        this.host=host;
        this.prefs=prefs;
        Dialog dialog=new Dialog(host,android.R.style.Theme_Material_NoActionBar_Fullscreen);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout shell=new LinearLayout(host);
        shell.setPadding(dp(20),dp(14),dp(20),dp(14));
        shell.setBackgroundColor(INK);
        LinearLayout rail=new LinearLayout(host);
        rail.setOrientation(LinearLayout.VERTICAL);
        shell.addView(rail,new LinearLayout.LayoutParams(dp(162),-1));
        rail.addView(label("SETTINGS",21,GOLD),-1,dp(48));
        for (String name:new String[]{"Video","Audio","Controls","Game"}) {
            TextView t=action(name);
            int i=tabs.size();
            tabs.add(t);
            t.setOnClickListener(v->select(i));
            rail.addView(t,-1,dp(41));
        }
        rail.addView(new View(host),new LinearLayout.LayoutParams(-1,0,1));
        TextView done=action("Done");
        done.setBackground(fill(GOLD));
        done.setTextColor(INK);
        done.setOnClickListener(v->dialog.dismiss());
        rail.addView(done,-1,dp(44));
        ScrollView scroll=new ScrollView(host);
        body=new LinearLayout(host);
        body.setPadding(dp(24),0,0,0);
        body.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(body);
        shell.addView(scroll,new LinearLayout.LayoutParams(0,-1,1));
        dialog.setContentView(shell);
        select(0);
        dialog.show();
    }

    private LinearLayout row(String title) {
        LinearLayout row=new LinearLayout(host);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14),0,dp(8),0);
        row.setBackground(fill(0xff142e53));
        row.addView(label(title,15,Color.WHITE),new LinearLayout.LayoutParams(0,-1,1));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(50));
        lp.bottomMargin=dp(6);
        body.addView(row,lp);
        return row;
    }
    private void choice(String title,String key,int fallback,String... names) {
        LinearLayout row=row(title);
        List<TextView> chips=new ArrayList<>();
        for (String name:names) {
            int index=chips.size();
            TextView chip=action(name);
            chips.add(chip);
            chip.setOnClickListener(v->{
                prefs.edit().putInt(key,index).apply();
                highlight(chips,index);
            });
            row.addView(chip,new LinearLayout.LayoutParams(-2,dp(36)));
        }
        highlight(chips,prefs.getInt(key,fallback));
    }
    private void highlight(List<TextView> list,int selected) {
        for(int i=0;i<list.size();i++){
            list.get(i).setTextColor(i==selected?INK:0xffbbd4f7);
            list.get(i).setBackground(fill(i==selected?CYAN:Color.TRANSPARENT));
        }
    }
    private void toggle(String title,String key,boolean fallback) {
        LinearLayout row=row(title);
        List<TextView> chips=new ArrayList<>();
        for(String name:new String[]{"Off","On"}) {
            int index=chips.size();
            TextView chip=action(name);
            chips.add(chip);
            chip.setOnClickListener(v->{
                prefs.edit().putBoolean(key,index==1).apply();
                highlight(chips,index);
            });
            row.addView(chip,new LinearLayout.LayoutParams(dp(54),dp(36)));
        }
        highlight(chips,prefs.getBoolean(key,fallback)?1:0);
    }
    private void level(String title,String key,int fallback) {
        LinearLayout row=row(title);
        SeekBar slider=new SeekBar(new android.view.ContextThemeWrapper(host,android.R.style.Theme_Material));
        slider.setProgressTintList(android.content.res.ColorStateList.valueOf(CYAN));
        slider.setThumbTintList(android.content.res.ColorStateList.valueOf(GOLD));
        slider.setContentDescription(title);
        slider.setMax(100);
        slider.setProgress(prefs.getInt(key,fallback));
        TextView value=label(slider.getProgress()+"%",14,CYAN);
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){
            public void onProgressChanged(SeekBar s,int n,boolean user) {
                value.setText(n+"%");
                if(user) prefs.edit().putInt(key,n).apply();
            }
            public void onStartTrackingTouch(SeekBar s){}
            public void onStopTrackingTouch(SeekBar s){}
        });
        row.addView(slider,new LinearLayout.LayoutParams(0,-2,2));
        row.addView(value,dp(55),-1);
    }
    private void select(int page) {
        highlight(tabs,page);
        body.removeAllViews();
        body.addView(label(new String[]{"DISPLAY & QUALITY","SOUND MIX","INPUT","GAME OPTIONS"}[page],17,CYAN),-1,dp(48));
        switch(page) {
        case 0:
            choice("Aspect ratio","aspect",0,"4:3","16:9","21:9");
            choice("Render scale","scale",0,"1×","2×","3×","4×");
            choice("MSAA","msaa",0,"Off","2×","4×");
            choice("Texture filtering","af",4,"1×","2×","4×","8×","16×");
            toggle("Edge smoothing","edges",false);
            toggle("Smooth 60 FPS  ·  Offline","smooth",false);
            toggle("Dynamic shadows","shadows",true);
            break;
        case 1:
            level("Master","master",100);
            level("Music","music",100);
            level("Effects","effects",100);
            level("Voices","voices",100);
            break;
        case 2:
            toggle("Touch controls (side panels in 4:3)","touch",true);
            level("Touch opacity","opacity",100);
            level("Gamepad rumble","rumble",100);
            break;
        case 3:
            toggle("Skip intro","skip",false);
            if(HdPack.folder().isDirectory()) toggle("HD textures · Offline","hdPack",true);
            else {
                TextView download=action("Download HD 4× from GitHub · 2.58 GB");
                download.setOnClickListener(v -> HdPack.install(host,null));
                body.addView(download);
                TextView zip=action("Import both HD ZIPs");
                zip.setOnClickListener(v -> HdPack.pick(host));
                body.addView(zip);
            }
            toggle("HD English dialogue","hdText",true);
            break;
        }
        body.addView(label("Changes apply at the next launch.",12,0xff9cb9de),-1,dp(34));
        ((ScrollView)body.getParent()).scrollTo(0,0);
    }
}
