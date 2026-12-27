package dev.ch1ppy.sonicshuffle;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Locale;

/** SS31 covers the exact native client and mounted files. Visual HD selection does not change it. */
final class OnlinePacks {
    private static final String NATIVE_CLIENT_SHA="76d1b5168762bebca6eff868b6756ec25cd8f2eabc3c62980a0c5dcd22994d70";
    private static final String CLIENT_SHA="4fb6778832d89bcaac5cb32281c898677f6fef227696f8ffb3911eff34b340f8";
    private static final String CLEAN_CLIENT_SHA="8f2b7da4561df4e2a363293fa4b7ec2ca10e8f76b5f5858c5b40ed0e48b5df9c";
    private static final String[] BANKS={"SpaceCatalog.txt","MAPDATA","Light","Bestiary","Players",
            "Sound","Textures","HD","Spaces"};
    private final MessageDigest digest;
    private final byte[] buffer=new byte[65536];

    OnlinePacks() throws IOException { digest=ModFiles.sha256(); }

    private void update(String text) {
        digest.update(text.getBytes(StandardCharsets.UTF_8));
    }

    private void add(File base, File file, boolean translation) throws IOException {
        if (java.nio.file.Files.isSymbolicLink(file.toPath()))
            throw new IOException("Linked files are not allowed in an online game.");
        if (file.isDirectory()) {
            File[] files=ModFiles.children(file);
            Arrays.sort(files);
            for (File child:files) add(base,child,translation);
        } else {
            String name=file.getName().toLowerCase(Locale.ROOT);
            if (translation && !name.endsWith(".ru") && !name.endsWith(".png") && !name.endsWith(".bin")) return;
            update(base.toPath().relativize(file.toPath()).toString()+"\0");
            ModFiles.hashFile(digest,file,buffer);
        }
    }

    String key(File binary, File config, File root, String selection) throws IOException {
        String codes=selection.replace("H","");
        if (!codes.matches("M?R?S?C?U?") || codes.isEmpty())
            throw new IOException("Choose at least one mod for this room.");
        String actual = ModFiles.sha256(binary);
        boolean nativeClient = NATIVE_CLIENT_SHA.equals(actual);
        if (!nativeClient && !CLIENT_SHA.equals(actual) && !CLEAN_CLIENT_SHA.equals(actual))
            throw new IOException("This native client has not been verified for modded online play.");
        digest.reset();
        update(nativeClient ? "StationSquareOnline\0USA-5.0-native\0" : "StationSquareOnline\0USA-5.0-RC11\0");
        update("sonicshuffle.toml\0");
        ModFiles.hashFile(digest,config,buffer);
        for (String bank:BANKS) {
            File dir=new File(root,bank);
            if (dir.exists()) add(root,dir,false);
        }
        update(codes.replace("U",""));
        String signature="Station-Square:3.0:"+ModFiles.hex(digest.digest());
        if (codes.contains("U")) {
            File ru=new File(root,"Russian");
            add(ru,ru,true);
            signature+=";RU:"+ModFiles.hex(digest.digest());
        }
        update(signature);
        return "SS31-"+codes+"-"+ModFiles.hex(digest.digest());
    }
}
