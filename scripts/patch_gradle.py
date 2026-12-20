#!/usr/bin/env python3
"""
Run after `npx cap add android`. Injects a release signingConfig into
android/app/build.gradle that reads the keystore from environment
variables (set from GitHub Actions secrets) rather than from any file
committed to the repo, bumps versionCode/versionName if given, raises
minSdkVersion to 24, and raises compileSdkVersion/targetSdkVersion to
36 (Play Console's current minimums).

Usage: python3 scripts/patch_gradle.py [versionCode] [versionName]
"""
import re
import sys
import os

GRADLE_PATH = os.path.join("android", "app", "build.gradle")
VARIABLES_PATH = os.path.join("android", "variables.gradle")

with open(GRADLE_PATH, "r", encoding="utf-8") as f:
    content = f.read()

if "RELEASE_STORE_FILE" in content:
    print("build.gradle already patched, skipping signing-config injection.")
else:
    signing_block = """
    signingConfigs {
        release {
            storeFile file(System.getenv("RELEASE_STORE_FILE") ?: "release.keystore")
            storePassword System.getenv("RELEASE_STORE_PASSWORD")
            keyAlias System.getenv("RELEASE_KEY_ALIAS")
            keyPassword System.getenv("RELEASE_KEY_PASSWORD")
        }
    }
"""
    content = re.sub(r"(android\s*\{)", r"\1" + signing_block, content, count=1)
    content = re.sub(
        r"(buildTypes\s*\{\s*release\s*\{)",
        r"\1\n            signingConfig signingConfigs.release",
        content,
        count=1,
    )

if len(sys.argv) >= 2 and sys.argv[1]:
    content = re.sub(r"versionCode\s+\d+", f"versionCode {sys.argv[1]}", content)
if len(sys.argv) >= 3 and sys.argv[2]:
    content = re.sub(r'versionName\s+"[^"]*"', f'versionName "{sys.argv[2]}"', content)

with open(GRADLE_PATH, "w", encoding="utf-8") as f:
    f.write(content)

print("build.gradle patched successfully.")

if os.path.exists(VARIABLES_PATH):
    with open(VARIABLES_PATH, "r", encoding="utf-8") as f:
        vcontent = f.read()
    vcontent = re.sub(r"minSdkVersion\s*=\s*\d+", "minSdkVersion = 24", vcontent)
    vcontent = re.sub(r"compileSdkVersion\s*=\s*\d+", "compileSdkVersion = 36", vcontent)
    vcontent = re.sub(r"targetSdkVersion\s*=\s*\d+", "targetSdkVersion = 36", vcontent)
    with open(VARIABLES_PATH, "w", encoding="utf-8") as f:
        f.write(vcontent)
    print("variables.gradle patched: minSdk 24, compileSdk/targetSdk 36.")

# --- Patch AndroidManifest.xml: SET_ALARM permission + intent query ---
MANIFEST_PATH = os.path.join("android", "app", "src", "main", "AndroidManifest.xml")
if os.path.exists(MANIFEST_PATH):
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        mcontent = f.read()

    if "com.android.alarm.permission.SET_ALARM" not in mcontent:
        mcontent = mcontent.replace(
            "</manifest>",
            '    <uses-permission android:name="com.android.alarm.permission.SET_ALARM" />\n</manifest>',
            1,
        )

    if "android.intent.action.SET_ALARM" not in mcontent:
        queries_block = (
            "    <queries>\n"
            "        <intent>\n"
            '            <action android:name="android.intent.action.SET_ALARM" />\n'
            "        </intent>\n"
            "    </queries>\n"
        )
        mcontent = mcontent.replace("</manifest>", queries_block + "</manifest>", 1)

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        f.write(mcontent)
    print("AndroidManifest.xml patched with SET_ALARM permission & query.")

# --- Inject AlarmPlugin.java + register it in MainActivity.java ---
JAVA_DIR = os.path.join("android", "app", "src", "main", "java", "academy", "quran", "sira")
os.makedirs(JAVA_DIR, exist_ok=True)

ALARM_PLUGIN_JAVA = """package academy.quran.sira;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.provider.AlarmClock;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;

@CapacitorPlugin(name = "Alarm")
public class AlarmPlugin extends Plugin {
    @PluginMethod
    public void setAlarm(PluginCall call) {
        int hour = call.getInt("hour", 18);
        int minutes = call.getInt("minutes", 0);
        String message = call.getString("message", "Sira Quran Study");

        Intent intent = new Intent(AlarmClock.ACTION_SET_ALARM);
        intent.putExtra(AlarmClock.EXTRA_HOUR, hour);
        intent.putExtra(AlarmClock.EXTRA_MINUTES, minutes);
        intent.putExtra(AlarmClock.EXTRA_MESSAGE, message);
        intent.putExtra(AlarmClock.EXTRA_DAYS, new ArrayList<>(Arrays.asList(
            Calendar.SUNDAY,
            Calendar.MONDAY,
            Calendar.TUESDAY,
            Calendar.WEDNESDAY,
            Calendar.THURSDAY,
            Calendar.FRIDAY,
            Calendar.SATURDAY
        )));
        intent.putExtra(AlarmClock.EXTRA_SKIP_UI, false);

        try {
            getActivity().startActivity(intent);
            call.resolve();
        } catch (ActivityNotFoundException e) {
            call.reject("No alarm clock app found on this device", e);
        }
    }
}
"""

with open(os.path.join(JAVA_DIR, "AlarmPlugin.java"), "w", encoding="utf-8") as f:
    f.write(ALARM_PLUGIN_JAVA)
print("AlarmPlugin.java written.")

MAIN_ACTIVITY_JAVA = """package academy.quran.sira;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(AlarmPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
"""

with open(os.path.join(JAVA_DIR, "MainActivity.java"), "w", encoding="utf-8") as f:
    f.write(MAIN_ACTIVITY_JAVA)
print("MainActivity.java patched with AlarmPlugin registration.")

