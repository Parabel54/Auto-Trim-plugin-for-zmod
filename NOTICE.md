# Notices

Deep Calibration Development Beta is distributed under the accompanying GNU GPL version 3 license. The implementation uses the supplied zMod/Klipper public runtime objects and follows the native motion-report trap-queue lookup. Source fixtures retain original author/license headers and are included for audit/testing, not installed as replacements.

zMod source: ghzserg/zmod and named contributors in the original files; the supplied zMod Apache 2.0 license is included under reference/. Klipper source: Kevin O'Connor, Dmitry Butyugin and other authors identified in retained headers, under GPLv3.

The contact map (`deep_calibration_contact.py`, beta 10.4.0) builds on an idea and a finding by azkodi4u: the AD5X bed gives way more at the back, so one fixed probe offset makes the mesh wrong there (kiln-zero-gram-mesh, https://github.com/azkodi4u/kiln-zero-gram-mesh, GPL-3.0). The way to find the contact, pressing down in steps and extending the fitted force line to 0 g, is that of Kiln OS's Z_OFFSET_ESTIMATE (https://github.com/kilnos-labs/kiln-os, GPL-3.0), which that plugin uses. The code here was written separately for zMod.

The earlier Auto Trim cell addon supplied in this development thread established the raw-reply observer approach; this plugin has its own bounded capture and does not install or modify that addon. Native serial ownership and native collision protection remain with zMod.

Beta 3 also adapts and namespaces the earlier Live Z Mesh Compensation diagnostic and AD5X preparation code developed in this workspace. Retained native wipe-path fixtures preserve zMod attribution. Those earlier projects remain separate reference sources; this package bundles its own helper and does not install the older live_z_mesh extra.
