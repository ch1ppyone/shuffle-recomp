package org.libsdl.app;

import android.content.Context;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.util.Log;

class SDLAudioManager {
    protected static final String TAG = "SDLAudio";

    private static AudioManager mAudioManager;
    private static boolean mRegistered;

    private static final AudioDeviceCallback mAudioDeviceCallback = new AudioDeviceCallback() {
        @Override
        public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
            for (AudioDeviceInfo deviceInfo : addedDevices) {
                nativeAddAudioDevice(deviceInfo.isSink(), deviceInfo.getProductName().toString(), deviceInfo.getId());
            }
        }

        @Override
        public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
            for (AudioDeviceInfo deviceInfo : removedDevices) {
                nativeRemoveAudioDevice(deviceInfo.isSink(), deviceInfo.getId());
            }
        }
    };

    static synchronized void setContext(Context context) {
        unregisterAudioDeviceCallback();
        mAudioManager = context == null ? null : context.getApplicationContext().getSystemService(AudioManager.class);
    }

    private static synchronized AudioDeviceInfo findDevice(int direction, int deviceId) {
        if (mAudioManager == null) return null;
        for (AudioDeviceInfo device : mAudioManager.getDevices(direction)) {
            if (device.getId() == deviceId) return device;
        }
        return null;
    }

    private static AudioDeviceInfo getInputAudioDeviceInfo(int deviceId) {
        return findDevice(AudioManager.GET_DEVICES_INPUTS, deviceId);
    }

    private static AudioDeviceInfo getPlaybackAudioDeviceInfo(int deviceId) {
        return findDevice(AudioManager.GET_DEVICES_OUTPUTS, deviceId);
    }

    static synchronized void registerAudioDeviceCallback() {
        if (mAudioManager == null || mRegistered) return;
        // Get an initial list before hotplug callbacks fire.
        for (AudioDeviceInfo dev : mAudioManager.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
            if (dev.getType() == AudioDeviceInfo.TYPE_TELEPHONY) {
                continue;  // Device cannot be opened
            }
            nativeAddAudioDevice(dev.isSink(), dev.getProductName().toString(), dev.getId());
        }
        for (AudioDeviceInfo dev : mAudioManager.getDevices(AudioManager.GET_DEVICES_INPUTS)) {
            nativeAddAudioDevice(dev.isSink(), dev.getProductName().toString(), dev.getId());
        }
        mAudioManager.registerAudioDeviceCallback(mAudioDeviceCallback, null);
        mRegistered = true;
    }

    static synchronized void unregisterAudioDeviceCallback() {
        if (!mRegistered) return;
        mAudioManager.unregisterAudioDeviceCallback(mAudioDeviceCallback);
        mRegistered = false;
    }

    /** This method is called by SDL using JNI. */
    static void audioSetThreadPriority(boolean recording, int device_id) {
        try {

            /* Set thread name */
            if (recording) {
                Thread.currentThread().setName("SDLAudioC" + device_id);
            } else {
                Thread.currentThread().setName("SDLAudioP" + device_id);
            }

            /* Set thread priority */
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_AUDIO);

        } catch (Exception e) {
            Log.v(TAG, "modify thread properties failed " + e.toString());
        }
    }

    static native void nativeSetupJNI();

    static native void nativeRemoveAudioDevice(boolean recording, int deviceId);

    static native void nativeAddAudioDevice(boolean recording, String name, int deviceId);

}
