package dev.ch1ppy.sonicshuffle;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.zip.GZIPInputStream;

/** Private, disposable disc view for the deterministic client. Original tracks are read-only. */
final class DiscCompatibility {
    private static final int BASE=45000, SECTOR=2048, DATA_SIZE=504150*SECTOR;
    private static final int FIRST_SIZE=9396*SECTOR, AUDIO_SIZE=526*2352;
    private static final String TRACK_SHA="dae68527219e6686a79d87b7ed3ce65c5be01c7d0be214aab66eaf5bed23dbfd";
    private static final byte[] SHEET=("3\n1 0 4 2048 t1.bin 0\n2 9546 0 2352 t2.raw 0\n3 45000 4 2048 t3.bin 0\n")
            .getBytes(StandardCharsets.US_ASCII);

    private static int number(DataInputStream in) throws IOException {
        return Integer.reverseBytes(in.readInt());
    }

    private static void require(boolean valid) throws IOException {
        if (!valid) throw new IOException("Invalid compatibility data or damaged source disc.");
    }

    private static byte[] apply(DataInputStream in, int remaining, byte[] source, int length) throws IOException {
        byte[] output=new byte[length];
        int dst=0;
        long src=0;
        while (remaining>0) {
            require(remaining>=12);
            int diff=number(in), extra=number(in), seek=number(in);
            remaining-=12;
            require(diff>=0 && extra>=0 && diff<=remaining && extra<=remaining-diff
                    && diff+extra<=length-dst);
            in.readFully(output,dst,diff+extra);
            for (int i=0;i<diff;i++,src++)
                if (src>=0 && src<source.length) output[dst+i]+=source[(int)src];
            src+=seek;
            dst+=diff+extra;
            remaining-=diff+extra;
        }
        require(dst==length);
        return output;
    }

    private static void writeTrack(DiscReader reader, InputStream patch, File track) throws IOException {
        try (DataInputStream in=new DataInputStream(new BufferedInputStream(new GZIPInputStream(patch,65536),65536));
             RandomAccessFile out=new RandomAccessFile(track,"rw")) {
            out.setLength(DATA_SIZE);
            require(in.readLong()==0x535347444930310aL); // SSGDI01 LF
            byte[] expected=new byte[32];
            MessageDigest hash=ModFiles.sha256();
            for (int i=0;i<486;i++) {
                int lba=number(in), size=number(in), dst=number(in), length=number(in), diff=number(in);
                require(lba>=BASE && lba<BASE+504150 && dst>=BASE && dst<BASE+504150);
                long pos=(long)(dst-BASE)*SECTOR;
                require(size>0 && length>0 && pos+length<=DATA_SIZE && diff>=0 && diff<=10*1024*1024);
                in.readFully(expected);
                out.seek(pos);
                if (diff==0) {
                    require(size==length);
                    for (int offset=0;offset<size;offset+=256*1024) {
                        byte[] bytes=reader.read(lba+offset/SECTOR,Math.min(size-offset,256*1024));
                        hash.update(bytes);
                        out.write(bytes);
                    }
                } else {
                    require(size<=10*1024*1024 && length<=10*1024*1024);
                    byte[] bytes=apply(in,diff,reader.read(lba,size),length);
                    hash.update(bytes);
                    out.write(bytes);
                }
                require(Arrays.equals(hash.digest(),expected));
            }
            require(in.read()==-1);
        }
        require(TRACK_SHA.equals(ModFiles.sha256(track)));
    }

    private static void blank(File dir, String name, int size) throws IOException {
        try (RandomAccessFile file=new RandomAccessFile(new File(dir,name),"rw")) { file.setLength(size); }
    }

    static File prepare(File root, File image, String region, DiscReader reader, InputStream patch) throws IOException {
        require(region.equals("Europe") || region.equals("Japan"));
        // Tie cache reuse to the user's current import, including all files of a multi-track disc.
        StringBuilder id=new StringBuilder(region).append('\n').append(image.getAbsolutePath());
        File[] tracks=ModFiles.children(image.getParentFile());
        Arrays.sort(tracks);
        for (File file:tracks) if (file.isFile()) id.append('\n').append(file.getName())
                .append(':').append(file.length()).append(':').append(file.lastModified());
        byte[] stamp=ModFiles.sha256().digest(id.toString().getBytes(StandardCharsets.UTF_8));
        File cache=new File(root,"common-disc");
        File descriptor=new File(cache,"cache.gdi");
        File track=new File(cache,"t3.bin");
        File marker=new File(cache,"source");
        if (marker.length()==stamp.length && Arrays.equals(Files.readAllBytes(marker.toPath()),stamp)
                && descriptor.length()==SHEET.length && Arrays.equals(Files.readAllBytes(descriptor.toPath()),SHEET)
                && new File(cache,"t1.bin").length()==FIRST_SIZE && new File(cache,"t2.raw").length()==AUDIO_SIZE
                && track.length()==DATA_SIZE && TRACK_SHA.equals(ModFiles.sha256(track))) return descriptor;
        if (cache.exists()) ModFiles.discard(cache);
        File stage=new File(root,"common-disc.partial");
        if (stage.exists()) ModFiles.discard(stage);
        if (!stage.mkdir()) throw new IOException("Cannot create the compatibility cache.");
        try {
            blank(stage,"t1.bin",FIRST_SIZE);
            blank(stage,"t2.raw",AUDIO_SIZE);
            writeTrack(reader,patch,new File(stage,"t3.bin"));
            Files.write(new File(stage,"cache.gdi").toPath(),SHEET);
            Files.write(new File(stage,"source").toPath(),stamp);
            Files.move(stage.toPath(),cache.toPath(),StandardCopyOption.ATOMIC_MOVE);
            return descriptor;
        } finally { if (stage.exists()) ModFiles.discard(stage); }
    }
}
