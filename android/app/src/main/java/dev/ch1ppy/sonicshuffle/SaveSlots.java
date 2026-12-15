package dev.ch1ppy.sonicshuffle;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.nio.charset.StandardCharsets;

final class SaveSlots {
    private static int word(byte[] bytes, int i) {
        return (bytes[i] & 255) | ((bytes[i+1] & 255) << 8);
    }

    private static void validate(byte[] bytes) throws IOException {
        if (bytes.length != 2080 || bytes[0] != 0x33 ||
            !new String(bytes, 4, 12, StandardCharsets.US_ASCII).equals("SSHUFFLE.DAT") ||
            !new String(bytes, 32, 16, StandardCharsets.US_ASCII).equals("SONIC   SHUFFLE ") ||
            word(bytes,24) != 4 || word(bytes,26) != 0 || word(bytes,96) != 1 ||
            word(bytes,100) != 0 || word(bytes,104) != 976 || word(bytes,106) != 0)
            throw new IOException("Invalid save file");
        int crc = 0;
        for (int i=32; i<1648; i++) {
            if (i!=102 && i!=103) crc ^= (bytes[i] & 255) << 8;
            for (int bit=0; bit<8; bit++)
                crc = ((crc << 1) ^ ((crc & 0x8000) == 0 ? 0 : 0x1021)) & 65535;
        }
        if (crc != word(bytes,102)) throw new IOException("Save checksum mismatch");
    }

    static void migrate(File dir) throws IOException {
        File source = new File(dir,"sonicshuffle.vmu");
        File target = new File(dir,"Slot-1.sav");
        if (target.exists() || !source.isFile()) return;
        if (source.length()!=131072) throw new IOException("Invalid legacy save");
        byte[] raw = Files.readAllBytes(source.toPath());
        for (int i=241*512; i<254*512; i+=32) {
            if (raw[i]!=0x33 || !new String(raw,i+4,12,StandardCharsets.US_ASCII).equals("SSHUFFLE.DAT")) continue;
            byte[] data = new byte[2080];
            System.arraycopy(raw,i,data,0,32);
            int block = word(raw,i+2);
            for (int n=0; n<4; n++) {
                if (block>=200) throw new IOException("Invalid legacy save block");
                System.arraycopy(raw,block*512,data,32+n*512,512);
                block = word(raw,254*512+block*2);
            }
            if (block!=0xfffa) throw new IOException("Incomplete legacy save");
            validate(data);
            Files.write(target.toPath(),data,java.nio.file.StandardOpenOption.CREATE_NEW);
            return;
        }
    }

    static File prepare(File dir, int slot) throws IOException {
        File file = new File(dir,"Slot-"+slot+".sav");
        if (file.exists()) {
            if (file.length()!=2080) throw new IOException("Invalid save size");
            validate(Files.readAllBytes(file.toPath()));
            File backups = new File(dir,"Backups/Slot-"+slot);
            Files.createDirectories(backups.toPath());
            File temp = File.createTempFile("launch",".tmp",backups);
            Files.copy(file.toPath(),temp.toPath(),StandardCopyOption.REPLACE_EXISTING);
            Files.move(temp.toPath(), new File(backups,"Before launch.sav").toPath(),
                       StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
        }
        return file;
    }
}
