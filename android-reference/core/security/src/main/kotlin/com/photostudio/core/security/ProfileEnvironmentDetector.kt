package com.photostudio.core.security

import android.app.admin.DevicePolicyManager
import android.content.Context
import android.os.Build
import android.os.Process
import android.os.UserManager
import com.photostudio.core.model.ProfileIsolationMode
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Detects whether PhotoStudio is running inside the personal profile or an isolated
 * profile (such as Samsung Secure Folder via Managed/Work Profile on One UI <= 7 or
 * Private Profile on One UI 8+ / Android 15+).
 */
@Singleton
class ProfileEnvironmentDetector @Inject constructor(
    @ApplicationContext private val context: Context,
) {
    fun detectIsolationMode(): ProfileIsolationMode {
        val userManager = context.getSystemService(Context.USER_SERVICE) as? UserManager
        val isSecondaryUserId = runCatching {
            val handleText = Process.myUserHandle().toString()
            // UserHandle{0} is the primary personal profile; Secure Folder typically uses 150+
            val parsed = handleText.substringAfter('{').substringBefore('}').toIntOrNull()
            parsed != null && parsed != 0
        }.getOrDefault(false)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && userManager != null) {
            if (userManager.isManagedProfile) {
                return ProfileIsolationMode.MANAGED_OR_WORK_PROFILE
            }
        }

        val dpm = context.getSystemService(Context.DEVICE_POLICY_SERVICE) as? DevicePolicyManager
        if (dpm != null && dpm.activeAdmins?.any { dpm.isProfileOwnerApp(it.packageName) } == true) {
            return ProfileIsolationMode.MANAGED_OR_WORK_PROFILE
        }

        if (isSecondaryUserId) {
            // Covers Android 15+ Private Space (One UI 8 Secure Folder) and non-zero Knox user IDs
            return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.VANILLA_ICE_CREAM) {
                ProfileIsolationMode.PRIVATE_SPACE_PROFILE
            } else {
                ProfileIsolationMode.MANAGED_OR_WORK_PROFILE
            }
        }

        return ProfileIsolationMode.PERSONAL_PROFILE
    }

    fun isIsolatedProfile(): Boolean = detectIsolationMode() != ProfileIsolationMode.PERSONAL_PROFILE
}
