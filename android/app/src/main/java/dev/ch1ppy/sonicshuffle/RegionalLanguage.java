package dev.ch1ppy.sonicshuffle;

import android.content.Context;
import java.io.DataInputStream;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.zip.GZIPInputStream;

/** Apply the desktop language edits to a private per-launch copy of the selected disc files. */
final class RegionalLanguage {
    private static void verify(byte[] data, byte[] hash, String name) throws IOException {
        try {
            if (!Arrays.equals(MessageDigest.getInstance("SHA-256").digest(data), hash))
                throw new IOException("Unexpected language resource: " + name);
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    static void prepare(Context context, DiscReader reader, String region, File russian,
                        File target, boolean ru) throws IOException {
        if (!region.equals("USA") && !region.equals("Japan") && !region.equals("Europe"))
            throw new IOException("Unknown disc region.");
        if (russian == null || !russian.isDirectory())
            throw new IOException("Install the Russian translation pack first.");
        // Europe changes the active language at runtime with the same five-button menu.
        String key = region + (ru && !region.equals("Europe") ? "-ru" : "");
        try (DataInputStream in = new DataInputStream(new GZIPInputStream(
                context.getAssets().open("Language/" + key + ".sslang")))) {
            int files = in.readUnsignedShort();
            if (files == 0 || files > 100) throw new IOException("Invalid language file count.");
            for (int i = 0; i < files; i++) {
                String name = in.readUTF();
                if (!name.matches("(MISCDATA|SUBPROG)/[A-Z0-9_]+[.](MDL|BIN|LPC)"))
                    throw new IOException("Invalid language filename.");
                byte[] original = reader.read(name);
                byte[] before = new byte[32], after = new byte[32];
                in.readFully(before);
                in.readFully(after);
                verify(original, before, name);
                int size = in.readInt();
                if (size < original.length || size > 2 * 1024 * 1024)
                    throw new IOException("Invalid language resource size.");
                byte[] result = Arrays.copyOf(original, size);
                int edits = in.readUnsignedShort();
                for (int j = 0; j < edits; j++) {
                    int offset = in.readInt(), count = in.readInt(), source = in.readInt();
                    if (offset < 0 || count <= 0 || offset > size - count)
                        throw new IOException("Invalid language edit.");
                    if (source == -1) {
                        in.readFully(result, offset, count);
                    } else if (source == -2) {
                        File mod = new File(russian, "Files/" + name);
                        if (mod.length() < offset + count || mod.length() > 2 * 1024 * 1024)
                            throw new IOException("Invalid Russian pack file: " + name);
                        System.arraycopy(Files.readAllBytes(mod.toPath()), offset, result, offset, count);
                    } else {
                        if (source < 0 || source > original.length - count)
                            throw new IOException("Invalid language source.");
                        System.arraycopy(original, source, result, offset, count);
                    }
                }
                verify(result, after, name);
                File output = new File(target, name);
                Files.createDirectories(output.toPath().getParent());
                Files.write(output.toPath(), result);
            }
            if (in.read() != -1) throw new IOException("Trailing language data.");
        }
    }
}
