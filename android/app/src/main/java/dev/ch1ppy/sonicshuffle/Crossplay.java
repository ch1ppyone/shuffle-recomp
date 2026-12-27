package dev.ch1ppy.sonicshuffle;

import android.util.JsonReader;
import android.util.Log;
import org.json.JSONArray;
import java.io.StringReader;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;
import okhttp3.*;

final class Crossplay extends WebSocketListener {
    interface Lobby {
        void status(String message);
        void launch();
    }
    private static final OkHttpClient CLIENT = new OkHttpClient.Builder()
            .followRedirects(false).pingInterval(5, TimeUnit.SECONDS).build();
    private final String join;
    private volatile Lobby lobby;
    private volatile WebSocket socket;
    volatile int players, seat;
    private volatile boolean started, closed;
    private final ArrayBlockingQueue<long[]> frames = new ArrayBlockingQueue<>(100);
    private final ArrayBlockingQueue<Integer> gates = new ArrayBlockingQueue<>(2);
    private int next;
    private int delay;

    static Request validate(String address, String code, String nick) {
        Request request = new Request.Builder().url(address).build();
        String host = request.url().host();
        if (!address.startsWith("wss://") && !(address.startsWith("ws://") &&
                host.matches("(127|10|192\\.168|172\\.(1[6-9]|2[0-9]|3[01]))\\.[0-9.]+")))
            throw new IllegalArgumentException("Use WSS or a local IPv4 address");
        if (!code.matches("[A-Z2-9]{6}") || nick.isEmpty() || nick.length()>16)
            throw new IllegalArgumentException("Enter a six-character code and a name (1–16 characters)");
        return request;
    }

    Crossplay(String address, String code, String nick, String key, Lobby listener) {
        Request request=validate(address,code,nick);
        String client="USA-5.0";
        if (key!=null) {
            if (!key.matches("SS31-(?=[MRSCU])M?R?S?C?U?-[0-9a-f]{64}"))
                throw new IllegalArgumentException("Invalid mod fingerprint.");
            client+="-"+key;
        }
        join = new JSONArray().put("join").put(6).put(nick).put(code).put(client).toString();
        lobby = listener;
        socket = CLIENT.newWebSocket(request, this);
    }

    @Override public void onOpen(WebSocket ws, Response response) {
        if (closed) ws.cancel(); else ws.send(join);
    }

    // The top bit of a Dreamcast pad is normally set. JSON double conversion
    // would silently discard the low button bits, so read the decimal token.
    private void pads(String data) throws Exception {
        try (JsonReader in = new JsonReader(new StringReader(data))) {
            in.beginArray();
            in.nextString();
            long[] row = new long[players+2];
            row[0] = in.nextInt();
            in.beginArray();
            for (int i=0;i<players;i++) row[2+i]=Long.parseUnsignedLong(in.nextString());
            in.endArray();
            row[1] = in.nextInt();
            in.endArray();
            if (row[0]!=next++ || row[1]<0 || row[1]>=(1<<players)-1 || !frames.offer(row))
                throw new IllegalStateException("Frame sequence error");
        }
    }

    @Override public void onMessage(WebSocket ws, String data) {
        if (closed) return;
        try {
            if (data.startsWith("[\"pads\"")) { pads(data); return; }
            JSONArray m = new JSONArray(data);
            switch (m.getString(0)) {
                case "room":
                    if (started || !m.isNull(6) || m.getBoolean(7)) {
                        stop("Join a new Versus game"); return;
                    }
                    JSONArray rows = m.getJSONArray(3);
                    players = rows.length();
                    seat = m.getInt(2);
                    if (players>4 || seat<0 || seat>=players) throw new IllegalArgumentException();
                    if (!rows.getJSONArray(seat).getBoolean(2)) ws.send("[\"ready\",true,null]");
                    lobby.status("Player "+(seat+1)+"  •  "+players+"/4 connected\nReady. Waiting for the host…");
                    break;
                case "start":
                    if (started || players<2 || !m.isNull(3)) throw new IllegalStateException();
                    started = true;
                    delay = Math.min(20,Math.max(3,3+m.getInt(1)/16));
                    Lobby callback = lobby;
                    lobby = null;
                    callback.launch();
                    break;
                case "go": gates.add(0); break;
                case "verified": gates.add(m.getInt(1)); break;
                case "error": case "end": stop(m.getString(1)); break;
                case "repair": case "replay": stop("State mismatch. Please restart the match."); break;
            }
        } catch (Exception e) {
            Log.e("ShuffleNet","Invalid message",e);
            stop("Invalid relay message");
        }
    }

    long[] exchange(int frame, long pad, long hash) {
        if (closed || !started) return null;
        try {
            if (frame%300==0) {
                String digest = Long.toUnsignedString(hash);
                Log.i("ShuffleNet","CHECK "+frame+" "+digest);
                socket.send(frame==0 ? "[\"loaded\"]" : "[\"check\","+frame+","+digest+"]");
                Integer verified = gates.poll(45, TimeUnit.SECONDS);
                if (verified==null || verified!=frame) throw new IllegalStateException();
                Log.i("ShuffleNet","Verified "+frame);
            }
            if (frame==0) for(int i=0;i<delay;i++) sendPad(i,0x808080800000ffffL);
            sendPad(frame+delay,pad);
            long[] row = frames.poll(40,TimeUnit.SECONDS);
            if (closed || row==null || row[0]!=frame) throw new IllegalStateException();
            return row;
        } catch (Exception e) {
            stop("Lost connection to the match");
            return null;
        }
    }

    private void sendPad(int frame,long bits) {
        if (!socket.send("[\"pad\","+frame+","+Long.toUnsignedString(bits)+"]"))
            throw new IllegalStateException();
    }

    synchronized void stop(String reason) {
        if (closed) return;
        closed=true;
        Log.i("ShuffleNet",reason);
        if (socket!=null) socket.close(1000,"");
        gates.offer(-1);
        frames.offer(new long[]{-1});
        if (lobby!=null) lobby.status(reason);
        lobby=null;
    }

    @Override public void onFailure(WebSocket ws, Throwable e, Response r) {
        stop("Connection failed. "+e.getMessage());
    }
    @Override public void onClosing(WebSocket ws,int code,String reason) { stop("Room closed"); }
}
