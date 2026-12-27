package dev.ch1ppy.sonicshuffle;

import java.io.*;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipEntry;

/** Private, immutable Android installs. A pack is authenticated before opening its ZIP. */
final class ModFiles {
    static final String CODES = "MRSCU";
    static final String[] NAMES = {"VS-Modes","Characters","Station-Square","City-Escape","Russian"};
    final File base;
    final String[] hashes;
    final int[] sizes, counts;

    ModFiles(File base, String[] hashes, int[] sizes, int[] counts) {
        this.base=base;
        this.hashes=hashes;
        this.sizes=sizes;
        this.counts=counts;
    }

    File pack(int i) { return new File(base,hashes[i]); }

    static MessageDigest sha256() throws IOException {
        try { return MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new IOException(e); }
    }

    static String hex(byte[] value) {
        StringBuilder text=new StringBuilder();
        for (byte b:value) text.append(String.format(Locale.ROOT,"%02x",b & 255));
        return text.toString();
    }

    static void hashFile(MessageDigest digest, File file, byte[] buffer) throws IOException {
        try (InputStream input=new FileInputStream(file)) {
            for (int n;(n=input.read(buffer))!=-1;) digest.update(buffer,0,n);
        }
    }

    static String sha256(File file) throws IOException {
        MessageDigest digest=sha256();
        hashFile(digest,file,new byte[256*1024]);
        return hex(digest.digest());
    }
    static void discard(File file) {
        File[] children=file.listFiles();
        if (children!=null) for (File child:children) discard(child);
        if (!file.delete()) file.deleteOnExit();
    }

    int install(InputStream from) throws IOException {
        Files.createDirectories(base.toPath());
        File archive=File.createTempFile("import-", ".zip", base);
        try {
            MessageDigest digest=sha256();
            int limit=0;
            for (int size:sizes) limit=Math.max(limit,size);
            byte[] buf=new byte[65536];
            try (OutputStream out=new FileOutputStream(archive)) {
                for (int n;(n=from.read(buf))!=-1;) {
                    if ((limit-=n)<0) throw new IOException("File exceeds the largest supported Android pack.");
                    digest.update(buf,0,n);
                    out.write(buf,0,n);
                }
            }
            int i=Arrays.asList(hashes).indexOf(hex(digest.digest()));
            if (i<0 || archive.length()!=sizes[i])
                throw new IOException("Choose an unmodified 3.0 ZIP. AI Upscale is desktop only.");
            if (!pack(i).exists()) {
                File stage=Files.createTempDirectory(base.toPath(), "install-").toFile();
                try (ZipInputStream zip=new ZipInputStream(new BufferedInputStream(new FileInputStream(archive)))) {
                    String prefix=NAMES[i]+"/";
                    int count=0;
                    for (ZipEntry file;(file=zip.getNextEntry())!=null;) {
                        String path=file.getName();
                        if (!path.startsWith(prefix) || file.isDirectory() || ++count>counts[i])
                            throw new IOException("Unexpected ZIP entry.");
                        File target=new File(stage,path.substring(prefix.length()));
                        if (!target.getCanonicalPath().startsWith(stage.getCanonicalPath()+File.separator))
                            throw new IOException("Invalid ZIP path.");
                        Files.createDirectories(target.getParentFile().toPath());
                        if (Files.copy(zip,target.toPath())==0) throw new IOException("Empty mod file.");
                    }
                    if (count!=counts[i]) throw new IOException("Incomplete ZIP.");
                    Files.move(stage.toPath(),pack(i).toPath(),StandardCopyOption.ATOMIC_MOVE);
                } finally { if (stage.exists()) discard(stage); }
            }
            return i;
        } finally { discard(archive); }
    }

    static void copyTree(File source,File target) throws IOException {
        if (source.isDirectory()) {
            Files.createDirectories(target.toPath());
            for (File f:children(source)) copyTree(f,new File(target,f.getName()));
        } else if (!target.exists()) {
            Files.copy(source.toPath(),target.toPath());
        } else if (!target.getName().equals("Escape.z") || target.length()!=source.length()
                || !sha256(target).equals(sha256(source))) {
            // Both pinned level archives ship the same Light/Escape.z.
            throw new IOException("Conflicting packs at "+target.getName());
        }
    }

    static File[] children(File dir) throws IOException {
        File[] entries=dir.listFiles();
        if (entries==null) throw new IOException("Cannot read "+dir.getName());
        return entries;
    }

    File mount(String selection, InputStream core) throws IOException {
        if (!selection.matches("M?R?S?C?U?H?") || selection.isEmpty() || selection.equals("H"))
            throw new IOException("Choose at least one mod.");
        String key=selection;
        for (int i=0;i<NAMES.length;i++) if (selection.indexOf(CODES.charAt(i))>=0) {
            if (!pack(i).isDirectory()) throw new IOException("Reinstall "+NAMES[i]);
            key+="-"+hashes[i].substring(0,16);
        }
        File root=new File(base,"rc10-"+key);
        if (root.isDirectory()) return root;
        File stage=Files.createTempDirectory(base.toPath(), "mount-").toFile();
        try {
            File start=new File(stage,"Players/SUBPROG/START.BIN");
            Files.createDirectories(start.getParentFile().toPath());
            Files.copy(core,start.toPath());
            for(int i=0;i<NAMES.length;i++) if(selection.indexOf(CODES.charAt(i))>=0)
                copyTree(pack(i), i==4 ? new File(stage,"Russian") : stage);
            Map<String,File> layers=new HashMap<>();
            boolean hd=selection.endsWith("H");
            for (String dir:new String[]{hd?"Russian/Textures-HD":"Russian/Textures","Textures","HD/Textures"}) {
                File folder=new File(stage,dir);
                if (!folder.isDirectory() || (!hd && dir.startsWith("HD/"))) continue;
                for (File png:children(folder)) {
                    String name=png.getName();
                    if (!name.matches(".*_[0-9A-Fa-f]{16}\\.png")) throw new IOException("Invalid texture "+name);
                    layers.put(name.substring(name.length()-20).toLowerCase(Locale.ROOT),png);
                }
            }
            if (!layers.isEmpty()) {
                File dir=new File(stage,"Layers");
                Files.createDirectory(dir.toPath());
                for (File png:layers.values()) Files.copy(png.toPath(),new File(dir,png.getName()).toPath());
            }
            Files.move(stage.toPath(),root.toPath(),StandardCopyOption.ATOMIC_MOVE);
            // Android blocks hard links. Keep only the active copy, never remove installed packs or saves.
            for (File old:children(base))
                if (old.getName().startsWith("rc10-") && !old.equals(root)) discard(old);
            return root;
        } finally { if(stage.exists()) discard(stage); }
    }
}
