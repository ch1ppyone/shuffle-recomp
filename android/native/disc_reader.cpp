// Read the same sectors as the game when validating a disc and mounting a language.
#include "dream/runtime/gdrom/mod_disc.h"
#include <jni.h>
#include <algorithm>
#include <array>
#include <cstring>

namespace {
using namespace dream::gdrom;
struct Reader {
    std::unique_ptr<Disc> disc;
    std::vector<IsoEntry> files;
};

std::string bytes(JNIEnv* env, jbyteArray data) {
    std::string result(static_cast<std::size_t>(env->GetArrayLength(data)), '\0');
    env->GetByteArrayRegion(data, 0, static_cast<jsize>(result.size()), reinterpret_cast<jbyte*>(result.data()));
    return result;
}

jbyteArray readData(JNIEnv* env, Reader* reader, std::uint32_t lba, std::uint32_t size) {
    if (!reader || !size || size > 16 * 1024 * 1024) return nullptr;
    const auto sectors = (size + kUserBytes - 1) / kUserBytes;
    const auto end = reader->disc->leadout_lba();
    if (lba > end || sectors > end - lba) return nullptr;
    std::vector<std::uint8_t> data(sectors * kUserBytes);
    for (std::uint32_t i = 0; i < sectors; ++i)
        if (!reader->disc->read_user(lba + i, data.data() + i * kUserBytes)) return nullptr;
    jbyteArray result = env->NewByteArray(static_cast<jsize>(size));
    if (result) env->SetByteArrayRegion(result, 0, static_cast<jsize>(size),
                                       reinterpret_cast<const jbyte*>(data.data()));
    return result;
}
}

extern "C" JNIEXPORT jlong JNICALL
Java_dev_ch1ppy_sonicshuffle_DiscReader_openImage(JNIEnv* env, jclass, jbyteArray path) {
    try {
        auto reader = std::make_unique<Reader>();
        std::string error;
        reader->disc = open_disc(bytes(env, path), error);
        if (!reader->disc) return 0;
        const auto* hd = reader->disc->hd_track();
        std::uint8_t header[kUserBytes];
        if (!hd || !reader->disc->read_user(hd->lba, header) ||
            std::memcmp(header + 0x60, "1ST_READ.BIN", 12) != 0 ||
            !list_iso9660(*reader->disc, reader->files)) return 0;
        return reinterpret_cast<jlong>(reader.release());
    } catch (const std::exception&) {
        return 0;
    }
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_dev_ch1ppy_sonicshuffle_DiscReader_readFile(JNIEnv* env, jclass, jlong handle, jbyteArray filename) {
    auto* reader = reinterpret_cast<Reader*>(handle);
    if (!reader) return nullptr;
    try {
        std::string name = bytes(env, filename);
        for (const auto& entry : reader->files) {
            if (entry.path == name && !entry.dir) return readData(env, reader, entry.lba, entry.size);
        }
    } catch (const std::exception&) {
        return nullptr;
    }
    return nullptr;
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_dev_ch1ppy_sonicshuffle_DiscReader_readSectors(JNIEnv* env, jclass, jlong handle, jint lba, jint size) {
    if (lba < 0 || size <= 0) return nullptr;
    try {
        return readData(env, reinterpret_cast<Reader*>(handle), static_cast<std::uint32_t>(lba),
                        static_cast<std::uint32_t>(size));
    } catch (const std::exception&) {
        return nullptr;
    }
}

extern "C" JNIEXPORT void JNICALL
Java_dev_ch1ppy_sonicshuffle_DiscReader_release(JNIEnv*, jclass, jlong handle) {
    delete reinterpret_cast<Reader*>(handle);
}
