package dev.ch1ppy.sonicshuffle;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;

/** The lobby and the SDL game share one process so that frame exchange never crosses Binder. */
public final class RoomActivity extends Activity implements Crossplay.Lobby {
    static volatile Crossplay session;
    private AlertDialog waiting;
    private boolean launched;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent data=getIntent();
        if (state!=null || session!=null) {
            finish();
            return;
        }
        waiting=new AlertDialog.Builder(this).setTitle("Online Versus")
                .setMessage("Connecting…").setNegativeButton("Leave",(d,w)->finish())
                .setOnCancelListener(d->finish()).show();
        String key=data.getStringExtra("signature");
        if (data.getStringExtra("mods").isEmpty() != (key==null)) {
            waiting.setMessage("The active mod selection has changed.");
            return;
        }
        try {
            session=new Crossplay(data.getStringExtra("address"),data.getStringExtra("room"),
                    data.getStringExtra("nickname"),key,this);
        } catch (IllegalArgumentException ex) { waiting.setMessage(ex.getMessage()); }
    }

    @Override public void status(String msg) {
        runOnUiThread(() -> {
            if (waiting!=null && waiting.isShowing()) waiting.setMessage(msg);
        });
    }

    @Override public void launch() {
        runOnUiThread(() -> {
            if (isFinishing() || isDestroyed() || session==null || !waiting.isShowing()) return;
            launched=true;
            startActivity(new Intent(getIntent()).setClass(this,ModActivity.class));
            finish();
        });
    }

    @Override protected void onDestroy() {
        if (waiting!=null) {
            waiting.dismiss();
            if (!launched && session!=null) {
                session.stop("Left room");
                session=null;
            }
        }
        super.onDestroy();
    }
}
