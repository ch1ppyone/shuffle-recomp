package dev.ch1ppy.sonicshuffle;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;

final class DiscReader implements AutoCloseable {
    static { System.loadLibrary("shuffle_disc"); }

    private static native long openImage(byte[] path);
    private static native byte[] readFile(long handle, byte[] name);
    private static native byte[] readSectors(long handle, int lba, int size);
    private static native void release(long handle);
    private long handle;

    DiscReader(File image) throws IOException {
        DiscImport.validate(image);
        handle = openImage(image.getAbsolutePath().getBytes(StandardCharsets.UTF_8));
        if (handle == 0) throw new IOException("Cannot read the Sonic Shuffle disc.");
    }

    synchronized byte[] read(String name) throws IOException {
        byte[] data = readFile(handle, name.getBytes(StandardCharsets.US_ASCII));
        if (data == null) throw new IOException("Missing or damaged disc file: " + name);
        return data;
    }

    synchronized byte[] read(int lba, int size) throws IOException {
        byte[] data = readSectors(handle, lba, size);
        if (data == null) throw new IOException("Cannot read disc sector " + lba);
        return data;
    }

    String region() throws IOException {
        byte[] hash;
        try {
            hash = MessageDigest.getInstance("SHA-1").digest(read("1ST_READ.BIN"));
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
        StringBuilder text = new StringBuilder();
        for (byte b : hash) text.append(String.format(Locale.ROOT, "%02x", b & 255));
        switch (text.toString()) {
            case "1a3b3633ac9f54168246f14828621b14ceceb2c0": return "USA";
            case "47d0d17915bc77550b68feb6ce730a43d1b94f8c": return "Europe";
            case "ce08aa2cab9e5b77dc7d3d7e974e5ff41e8382eb": return "Japan";
            default: throw new IOException("Unsupported disc. Use Sonic Shuffle USA or Europe V1.000, or Japan V1.001.");
        }
    }

    @Override public synchronized void close() {
        release(handle);
        handle = 0;
    }
}
