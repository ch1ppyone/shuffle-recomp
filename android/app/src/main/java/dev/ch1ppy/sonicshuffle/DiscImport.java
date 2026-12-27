package dev.ch1ppy.sonicshuffle;

import android.content.ContentResolver;
import android.net.Uri;
import java.io.*;
import java.util.*;
import java.util.regex.*;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipEntry;

final class DiscImport {
    static boolean image(String name) {
        return name.toLowerCase(Locale.ROOT).matches(".+\\.(chd|cdi|cue|gdi)");
    }
    static String safeName(String name) throws IOException {
        if (name==null || name.isEmpty() || name.contains("/") || name.contains("\\") ||
                name.startsWith(".") || name.contains("\n") || name.contains("\r"))
            throw new IOException("Invalid disc filename");
        return name;
    }

    static void validate(File image) throws IOException {
        String name=image.getName().toLowerCase(Locale.ROOT);
        if (name.endsWith(".cdi") || name.endsWith(".chd")) {
            try (RandomAccessFile in=new RandomAccessFile(image,"r")) {
                if (in.length()<16) throw new IOException("Incomplete disc image");
                if (name.endsWith(".chd")) {
                    if (in.readLong()!=0x4d436f6d70724844L) throw new IOException("Invalid CHD header");
                } else {
                    in.seek(in.length()-8);
                    int version=Integer.reverseBytes(in.readInt());
                    long offset=Integer.toUnsignedLong(Integer.reverseBytes(in.readInt()));
                    long start=version==0x80000006 ? in.length()-offset : offset;
                    if (version<0x80000004 || version>0x80000006 || start<=0 || start>in.length()-10)
                        throw new IOException("Invalid CDI header");
                    in.seek(start);
                    int sessions=in.readUnsignedByte()+256*in.readUnsignedByte();
                    if (sessions<1 || sessions>99) throw new IOException("Invalid CDI session count");
                }
            }
            return;
        }
        if (image.length()>1024*1024) throw new IOException("Invalid track list");
        boolean cue=name.endsWith(".cue");
        Pattern file=Pattern.compile(cue ? "(?i)^FILE\\s+(?:\"([^\"]+)\"|(\\S+))\\s+\\S+$" :
                "^\\d+\\s+\\d+\\s+[04]\\s+(?:2048|2336|2352)\\s+(?:\"([^\"]+)\"|(\\S+))\\s+\\d+$");
        int count=0, expected=0;
        for(String line:Files.readAllLines(image.toPath(),StandardCharsets.UTF_8)) {
            line=line.trim();
            if(line.isEmpty()) continue;
            if(cue && !line.toUpperCase(Locale.ROOT).startsWith("FILE")) continue;
            if(!cue && expected==0 && line.matches("[1-9][0-9]?")) {
                expected=Integer.parseInt(line);
                continue;
            }
            Matcher m=file.matcher(line);
            if(!m.matches()) throw new IOException("Invalid track list");
            String track=safeName(m.group(1)!=null?m.group(1):m.group(2));
            File data=new File(image.getParentFile(),track);
            if(!data.isFile() || data.length()<2048) throw new IOException("Select the sheet and all tracks together. Missing "+track);
            count++;
        }
        if(count==0 || (!cue && count!=expected)) throw new IOException("Incomplete track list");
    }

    static File copy(ContentResolver resolver,File dir,Map<String,Uri> files) throws IOException {
        boolean archive=files.size()==1 && safeName(files.keySet().iterator().next()).toLowerCase(Locale.ROOT).endsWith(".zip");
        String sheet=null;
        for(String name:files.keySet()) {
            if(image(safeName(name))) {
                if(sheet!=null) throw new IOException("Select only one disc at a time");
                sheet=name;
            }
        }
        if(sheet==null && !archive) throw new IOException("Select CHD, CDI, GDI, zipped GDI or CUE");
        File stage=Files.createTempDirectory(dir.toPath(),"disc-").toFile();
        boolean success=false;
        try {
            for(Map.Entry<String,Uri> entry:files.entrySet()) {
                try(InputStream in=resolver.openInputStream(entry.getValue())) {
                    if(in==null) throw new IOException("Unable to read "+entry.getKey());
                    if (archive) sheet = unpackGdi(in, stage);
                    else Files.copy(in,new File(stage,entry.getKey()).toPath());
                }
            }
            File result=new File(stage,sheet);
            try (DiscReader reader = new DiscReader(result)) { reader.region(); }
            success=true;
            return result;
        } finally {
            if(!success) {
                File[] partial=stage.listFiles();
                if(partial!=null) for(File f:partial) f.delete();
                stage.delete();
            }
        }
    }

    static String unpackGdi(InputStream source, File stage) throws IOException {
        String sheet = null;
        long remaining = 1536L * 1024 * 1024;
        int count = 0;
        byte[] buffer = new byte[65536];
        try (ZipInputStream zip = new ZipInputStream(new BufferedInputStream(source))) {
            for (ZipEntry file; (file = zip.getNextEntry()) != null;) {
                if (++count > 128) throw new IOException("Too many files in disc ZIP.");
                if (file.isDirectory()) continue;
                String path = file.getName();
                if (path.startsWith("/") || path.contains("\\") || path.contains("../"))
                    throw new IOException("Invalid disc ZIP path.");
                String name = safeName(path.substring(path.lastIndexOf('/') + 1));
                String lower = name.toLowerCase(Locale.ROOT);
                boolean gdi = lower.endsWith(".gdi");
                if (gdi) {
                    if (sheet != null) throw new IOException("Select one GDI per ZIP.");
                    sheet = name;
                }
                boolean track = gdi || lower.endsWith(".bin") || lower.endsWith(".raw");
                try (OutputStream out = track ? Files.newOutputStream(new File(stage, name).toPath(),
                         java.nio.file.StandardOpenOption.CREATE_NEW) : null) {
                    for (int n; (n = zip.read(buffer)) != -1;) {
                        if ((remaining -= n) < 0) throw new IOException("Disc ZIP is too large.");
                        if (out != null) out.write(buffer,0,n);
                    }
                }
            }
        }
        if (sheet == null) throw new IOException("Select a ZIP with one GDI and its tracks.");
        return sheet;
    }
}
