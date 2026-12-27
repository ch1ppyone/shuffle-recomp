package dev.ch1ppy.sonicshuffle;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.RandomAccessFile;
import java.nio.file.Files;
import java.nio.file.Path;

/** Exercise the Android importer and JNI disc bridge against the developer's own images. */
public final class DiscSmoke {
    private static void verify(boolean condition, String reason) {
        if (!condition) throw new AssertionError(reason);
    }

    private static void checkConversion(File scratch, File image, String region,
                                        DiscReader disc, Path delta) throws IOException {
        try (InputStream patch = Files.newInputStream(delta)) {
            File view = DiscCompatibility.prepare(scratch, image, region, disc, patch);
            try (DiscReader converted = new DiscReader(view)) {
                verify("USA".equals(converted.region()), "Wrong compatibility profile");
            }
        }
        try (InputStream empty = new ByteArrayInputStream(new byte[0])) {
            DiscCompatibility.prepare(scratch, image, region, disc, empty);
            File track = new File(scratch, "common-disc/t3.bin");
            try (RandomAccessFile file = new RandomAccessFile(track, "rw")) {
                int first = file.readUnsignedByte();
                file.seek(0);
                file.write(first ^ 1);
            }
            try {
                DiscCompatibility.prepare(scratch, image, region, disc, empty);
                throw new AssertionError("Corrupt track accepted");
            } catch (IOException expected) {
                verify(!track.exists() && !new File(scratch, "common-disc.partial").exists(),
                        "Corrupt or partial track left behind");
            }
        }
    }

    public static void main(String[] args) throws IOException {
        File scratch = new File(args[0]);
        String[] regions = {"USA", "Europe", "Japan"};
        for (int i = 0; i < regions.length; i++) {
            String region = regions[i];
            File image = new File(args[i + 2]);
            Path delta = Path.of(args[1], region + ".sscompat");
            try (DiscReader disc = new DiscReader(image)) {
                verify(region.equals(disc.region()), "Expected " + region);
                verify(disc.read("SUBPROG/START.BIN").length > 0, "Missing startup module");
                try {
                    disc.read(-1, 2048);
                    throw new AssertionError("Negative sector accepted");
                } catch (IOException expected) {
                    // The JNI bridge rejected the out-of-range request.
                }
                if (Files.exists(delta)) checkConversion(scratch, image, region, disc, delta);
            }
            File dir = new File(scratch, region);
            Files.createDirectories(dir.toPath());
            File slot = SaveSlots.prepare(dir, 1);
            verify(SaveSlots.russian(slot, region) == region.equals("USA"), "Wrong default");
            for (boolean ru : new boolean[]{true, false}) {
                SaveSlots.language(slot, ru);
                verify(SaveSlots.russian(slot, region) == ru, "Language preference not retained");
            }
            System.out.println(region + " disc and language OK"
                    + (Files.exists(delta) ? ", compatibility and cache OK" : ""));
        }
    }
}
