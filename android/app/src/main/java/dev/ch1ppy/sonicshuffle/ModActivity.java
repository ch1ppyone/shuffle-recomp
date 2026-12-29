package dev.ch1ppy.sonicshuffle;

import android.content.Intent;
import android.os.Bundle;
import android.system.ErrnoException;
import android.system.Os;
import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;

/** The native client caches the enabled packs during library initialization. */
public final class ModActivity extends GameActivity {
    @Override protected String[] getLibraries() {
        Intent game=getIntent();
        if (game.hasExtra("room") && !game.hasExtra("signature")) return new String[]{"SDL3","main"};
        String region=game.getBooleanExtra("common",false) ? "USA" : game.getStringExtra("region");
        return new String[]{"SDL3","Japan".equals(region)?"japan":"Europe".equals(region)?"europe":"station"};
    }

    @Override protected void main() {
        if (getIntent().hasExtra("room") && RoomActivity.session==null) return;
        int code=nativeRunMain(getMainSharedObject(),getMainFunction(),getArguments());
        if ((code==78 || code==79) && getIntent().hasExtra("language")) {
            Bundle result=new Bundle();
            result.putBinder("client",new android.os.Binder());
            setResult(code,new Intent().putExtras(result));
        }
    }

    @Override protected void onCreate(Bundle state) {
        Intent intent=getIntent();
        File base=MainActivity.sBase=new File(intent.getStringExtra("base"));
        File data=MainActivity.sData=new File(base,MainActivity.CONFIG_DIR);
        MainActivity.sConfig=new File(intent.getStringExtra("config"));
        MainActivity.sDisc=new File(intent.getStringExtra("disc"));
        MainActivity.sSave=new File(intent.getStringExtra("save"));
        MainActivity.sLogo=intent.getBooleanExtra("logo",false)?new File(data,"wordmark.png"):null;
        String code=intent.getStringExtra("mods");
        String root=intent.getStringExtra("root");
        String profile=MainActivity.sSave.getParent();
        boolean ru=code.contains("U");
        String content=code.replace("U","").replace("H","");
        String region=intent.getBooleanExtra("common",false) ? "USA" : intent.getStringExtra("region");
        String signature=intent.getStringExtra("signature");
        Crossplay match=RoomActivity.session;
        String language=intent.getStringExtra("language");
        try {
            // Some native globals decide whether to mount content when SDL loads the library.
            if (match!=null) {
                Os.setenv("SS_ONLINE_PLAYERS",Integer.toString(match.players),true);
                Os.setenv("SS_LOCAL_PORT",Integer.toString(match.seat),true);
                if (signature!=null) Os.setenv("SS_ONLINE_MODS","1",true);
            }
            Os.setenv("SS_ORIGINAL","1",true);
            Os.setenv("SS_LAUNCHER","1",true);
            Os.setenv("DREAMCOMP_SETTINGS",profile+"/Settings.ini",true);
            Os.unsetenv("SS_RU_CREDITS");
            if (language!=null) {
                File roles=new File(language,"Staff.ru");
                if (roles.isFile()) Os.setenv("SS_RU_CREDITS",roles.getAbsolutePath(),true);
                if ("Europe".equals(region)) {
                    Os.setenv("SS_EU_MESSAGES",language+"/MESRUS.BIN",true);
                    Os.setenv("SS_EU_LANGUAGE",SaveSlots.preference(MainActivity.sSave).getAbsolutePath(),true);
                    Os.setenv("SS_EU_TEXTURES",language+"/textures",true);
                } else {
                    Os.setenv("SS_NTSC_MENU",language+"/disc",true);
                    if ("Japan".equals(region) && ru) Os.setenv("SS_JP_RU",language,true);
                }
            }
            if ("USA".equals(region) && (match==null || signature!=null)) {
                Os.setenv("SS_TEXTURE_LAYERS","1",true);
                Os.setenv("SS_MOD_SIGNATURE",signature!=null ? signature : new File(root).getName(),true);
                Os.setenv("SS_VS_OPTIONS_DIR",profile,true);
                Os.setenv("SS_NATIVE_LANG",ru?"ru":"en",true);
                if(ru) Os.setenv("SS_RU_DATA",root+"/Russian",true);
                if(content.isEmpty() && match==null) Os.setenv("SS_GAMEPLAY","1",true);
                else {
                    Os.setenv("SS_NATIVE_DATA",root,true);
                    Os.setenv("SS_CONTENT",content,true);
                }
                if(code.contains("M")) {
                    Os.setenv("SS_PLAY_MODES","1",true);
                    Os.setenv("SS_SPACE_ART",root+"/Spaces",true);
                }
                if(code.contains("H")) Os.setenv("SS_MOD_HD","1",true);
                if(intent.getBooleanExtra("resume",false)) Os.setenv("SS_RESUME_VS","1",true);
                if(intent.getBooleanExtra("replace",false)) Os.setenv("SS_REPLACE_VS","1",true);
            }
        } catch(ErrnoException e) { throw new IllegalStateException("Cannot configure the mod session",e); }
        super.onCreate(state);
    }

    @Override protected String[] getArguments() {
        ArrayList<String> args=new ArrayList<>(Arrays.asList(super.getArguments()));
        if (getIntent().hasExtra("signature")) {
            args.add("--set");
            args.add("fps=60");
        }
        String region=getIntent().getStringExtra("region");
        String language=getIntent().getStringExtra("language");
        File layers=null;
        if ("USA".equals(region) || getIntent().getBooleanExtra("common",false)) layers=new File(getIntent().getStringExtra("root"),"Layers");
        else if (language!=null) {
            args.add("--mod");
            args.add(language+"/disc");
            if ("Japan".equals(region)) layers=new File(language,"textures");
        }
        if(layers!=null && layers.isDirectory()) {
            args.add("--texture-pack");
            args.add(layers.getAbsolutePath());
        }
        return args.toArray(new String[0]);
    }

    @Override protected void onDestroy() {
        super.onDestroy();
        // The lobby hands off to this private SDL activity. Drop native globals
        // after SDL joins so the next selection starts from a clean process.
        if (isFinishing()) System.exit(0);
    }
}
