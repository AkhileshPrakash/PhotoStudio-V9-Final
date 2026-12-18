package com.photostudio.gallery

import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import com.photostudio.gallery.cast.DlnaUpnpClient
import com.photostudio.gallery.cast.LocalCastMediaServer
import com.photostudio.gallery.ui.extras.ApkArchiveMetadata
import com.photostudio.gallery.ui.extras.ApkPackageMetadataInspector
import com.photostudio.gallery.ui.extras.ApkUpdateManager
import com.photostudio.gallery.ui.extras.ApkVerificationResult
import com.photostudio.gallery.ui.extras.GeoJsonMapHelper
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class Step4FeatureSecurityUnitTest {

    @get:Rule
    val tempFolder = TemporaryFolder()

    @Test
    fun `local cast server guards block vault, apk updates, and invalid byte ranges`() {
        assertTrue(LocalCastMediaServer.isPrivateInternalUri("file:///data/user/0/com.photostudio.gallery/files/vault/img.enc"))
        assertTrue(LocalCastMediaServer.isPrivateInternalUri("/data/data/com.photostudio.gallery/files/private_vault/item"))
        assertTrue(LocalCastMediaServer.isPrivateInternalUri("/files/apk_updates/update.apk"))
        assertFalse(LocalCastMediaServer.isPrivateInternalUri("content://media/external/images/media/101"))

        assertEquals(0L to 999L, LocalCastMediaServer.parseByteRange("bytes=0-", 1000L))
        assertEquals(100L to 499L, LocalCastMediaServer.parseByteRange("bytes=100-499", 1000L))
        assertEquals(500L to 999L, LocalCastMediaServer.parseByteRange("bytes=500-5000", 1000L))
        assertNull(LocalCastMediaServer.parseByteRange("bytes=1500-2000", 1000L))
        assertNull(LocalCastMediaServer.parseByteRange("items=0-5", 1000L))
    }

    @Test
    fun `dlna upnp client restricts endpoints to RFC-1918 LAN and generates valid SOAP payloads`() {
        // Private LAN hosts allowed
        assertTrue(DlnaUpnpClient.isPrivateLanHost("192.168.1.42"))
        assertTrue(DlnaUpnpClient.isPrivateLanHost("10.0.0.15"))
        assertTrue(DlnaUpnpClient.isPrivateLanHost("172.16.5.9"))
        assertTrue(DlnaUpnpClient.isPrivateLanHost("169.254.10.2"))

        // Public, loopback, and non-HTTP URLs rejected
        assertFalse(DlnaUpnpClient.isPrivateLanHost("8.8.8.8"))
        assertFalse(DlnaUpnpClient.isPrivateLanHost("127.0.0.1"))
        assertFalse(DlnaUpnpClient.isPrivateLanHost("172.32.0.1"))
        assertFalse(DlnaUpnpClient.isPrivateLanHttpUrl("https://192.168.1.42/desc.xml"))
        assertFalse(DlnaUpnpClient.isPrivateLanHttpUrl("http://example.com/desc.xml"))
        assertTrue(DlnaUpnpClient.isPrivateLanHttpUrl("http://192.168.1.42:8200/rootDesc.xml"))

        val ssdp = """
            HTTP/1.1 200 OK
            CACHE-CONTROL: max-age=1800
            LOCATION: http://192.168.1.42:49152/description.xml
            ST: urn:schemas-upnp-org:device:MediaRenderer:1
        """.trimIndent()
        assertEquals("http://192.168.1.42:49152/description.xml", DlnaUpnpClient.parseSsdpLocation(ssdp))

        assertEquals(
            "http://192.168.1.42:49152/AVTransport/control",
            DlnaUpnpClient.resolveControlUrl("http://192.168.1.42:49152/description.xml", "/AVTransport/control"),
        )

        val soap = DlnaUpnpClient.buildSetAvTransportUriSoap(
            serviceType = DlnaUpnpClient.AV_TRANSPORT_SERVICE_TYPE,
            mediaUrl = "http://192.168.1.8:45000/cast/tok/A&B.jpg",
            title = "Beach <Sunset>",
            mimeType = "image/jpeg",
            isVideo = false,
        )
        assertTrue(soap.contains("SetAVTransportURI"))
        assertTrue(soap.contains("<CurrentURI>http://192.168.1.8:45000/cast/tok/A&amp;B.jpg</CurrentURI>"))
        assertTrue(soap.contains("Beach &amp;lt;Sunset&amp;gt;"))
        assertTrue(soap.contains("A&amp;amp;B.jpg"))
        assertTrue(soap.contains("object.item.imageItem.photo"))
    }

    @Test
    fun `geojson map helper validates coordinates, offline graticule, OSM consent gating, and 64MB cap`() {
        assertEquals(64L * 1024L * 1024L, GeoJsonMapHelper.MAX_OFFLINE_CACHE_BYTES)
        assertTrue(GeoJsonMapHelper.isValidCoordinate(12.9716, 77.5946))
        assertFalse(GeoJsonMapHelper.isValidCoordinate(0.0, 0.0))
        assertFalse(GeoJsonMapHelper.isValidCoordinate(95.0, 77.0))
        assertFalse(GeoJsonMapHelper.isValidCoordinate(Double.NaN, 10.0))

        val sampleItems = listOf(
            MediaItem(
                id = "1",
                contentUri = "content://media/1",
                displayName = "Bengaluru.jpg",
                mimeType = "image/jpeg",
                mediaType = MediaType.IMAGE,
                sourceType = MediaSourceType.LOCAL,
                dateTakenMs = 1L,
                dateModifiedMs = 1L,
                sizeBytes = 100L,
            ) to (12.9716 to 77.5946),
            MediaItem(
                id = "2",
                contentUri = "content://media/2",
                displayName = "NullIsland.jpg",
                mimeType = "image/jpeg",
                mediaType = MediaType.IMAGE,
                sourceType = MediaSourceType.LOCAL,
                dateTakenMs = 1L,
                dateModifiedMs = 1L,
                sizeBytes = 100L,
            ) to (0.0 to 0.0),
        )
        val geoJson = Json.parseToJsonElement(GeoJsonMapHelper.buildFeatureCollectionJson(sampleItems)).jsonObject
        assertEquals("FeatureCollection", geoJson["type"]?.jsonPrimitive?.content)
        val features = geoJson["features"]?.jsonArray
        assertNotNull(features)
        assertEquals(1, features!!.size)
        assertEquals("Bengaluru.jpg", features[0].jsonObject["properties"]!!.jsonObject["name"]!!.jsonPrimitive.content)

        val offlineStyle = GeoJsonMapHelper.buildMapStyleJson(enableOnlineOsmTiles = false, mbtilesFilePath = null)
        assertFalse(offlineStyle.contains("tile.openstreetmap.org"))
        assertTrue(offlineStyle.contains("offline-graticule"))
        assertTrue(offlineStyle.contains("offline-graticule-layer"))

        val osmStyle = GeoJsonMapHelper.buildMapStyleJson(enableOnlineOsmTiles = true, mbtilesFilePath = null)
        assertTrue(osmStyle.contains("tile.openstreetmap.org/{z}/{x}/{y}.png"))

        val mbtilesStyle = GeoJsonMapHelper.buildMapStyleJson(enableOnlineOsmTiles = true, mbtilesFilePath = "/data/maps/offline.mbtiles")
        assertTrue(mbtilesStyle.contains("mbtiles:///data/maps/offline.mbtiles"))
        assertFalse(mbtilesStyle.contains("tile.openstreetmap.org"))
    }

    @Test
    fun `apk verifier deletes rejected archives across corrupt, hash, pkg, downgrade, signer and accepts valid release`() {
        val validCert = "ab".repeat(32)
        val payload = "signed-apk-contents-v3".toByteArray()
        val payloadSha = ApkUpdateManager.sha256Hex(payload)

        fun createInspector(archiveMeta: ApkArchiveMetadata?): ApkPackageMetadataInspector {
            return object : ApkPackageMetadataInspector {
                override val expectedPackageName = "com.photostudio.gallery"
                override val currentVersionCode = 2L
                override fun inspectArchive(apkFile: File): ApkArchiveMetadata? = archiveMeta
                override fun installedSigningCertSha256s(): Set<String> = setOf(validCert)
            }
        }

        // 1. Missing file
        val missing = ApkUpdateManager.verifyApkFileWithInspector(
            File(tempFolder.root, "missing.apk"),
            payloadSha,
            validCert,
            createInspector(null),
        )
        assertTrue(missing is ApkVerificationResult.Rejected)

        // 2. SHA-256 mismatch deletes file
        val badHashFile = tempFolder.newFile("badhash.apk").apply { writeBytes(payload) }
        val badHashRes = ApkUpdateManager.verifyApkFileWithInspector(
            badHashFile,
            "0".repeat(64),
            validCert,
            createInspector(ApkArchiveMetadata("com.photostudio.gallery", 3L, "0.3.0", setOf(validCert))),
        )
        assertTrue(badHashRes is ApkVerificationResult.Rejected)
        assertFalse(badHashFile.exists())

        // 3. Unparseable archive deletes file
        val corruptFile = tempFolder.newFile("corrupt.apk").apply { writeBytes(payload) }
        val corruptRes = ApkUpdateManager.verifyApkFileWithInspector(
            corruptFile,
            payloadSha,
            validCert,
            createInspector(null),
        )
        assertTrue(corruptRes is ApkVerificationResult.Rejected)
        assertFalse(corruptFile.exists())

        // 4. Wrong package ID deletes file
        val wrongPkgFile = tempFolder.newFile("wrongpkg.apk").apply { writeBytes(payload) }
        val wrongPkgRes = ApkUpdateManager.verifyApkFileWithInspector(
            wrongPkgFile,
            payloadSha,
            validCert,
            createInspector(ApkArchiveMetadata("com.evil.clone", 3L, "0.3.0", setOf(validCert))),
        )
        assertTrue(wrongPkgRes is ApkVerificationResult.Rejected)
        assertFalse(wrongPkgFile.exists())

        // 5. Downgrade deletes file
        val downgradeFile = tempFolder.newFile("downgrade.apk").apply { writeBytes(payload) }
        val downgradeRes = ApkUpdateManager.verifyApkFileWithInspector(
            downgradeFile,
            payloadSha,
            validCert,
            createInspector(ApkArchiveMetadata("com.photostudio.gallery", 1L, "0.1.0", setOf(validCert))),
        )
        assertTrue(downgradeRes is ApkVerificationResult.Rejected)
        assertFalse(downgradeFile.exists())

        // 6. Wrong signing cert deletes file
        val wrongCertFile = tempFolder.newFile("wrongcert.apk").apply { writeBytes(payload) }
        val wrongCertRes = ApkUpdateManager.verifyApkFileWithInspector(
            wrongCertFile,
            payloadSha,
            validCert,
            createInspector(ApkArchiveMetadata("com.photostudio.gallery", 3L, "0.3.0", setOf("cd".repeat(32)))),
        )
        assertTrue(wrongCertRes is ApkVerificationResult.Rejected)
        assertFalse(wrongCertFile.exists())

        // 7. Valid release passes and preserves file
        val validFile = tempFolder.newFile("valid.apk").apply { writeBytes(payload) }
        val validRes = ApkUpdateManager.verifyApkFileWithInspector(
            validFile,
            payloadSha,
            validCert,
            createInspector(ApkArchiveMetadata("com.photostudio.gallery", 3L, "0.3.0-rc1", setOf(validCert))),
        )
        assertTrue(validRes is ApkVerificationResult.Verified)
        assertEquals(3L, (validRes as ApkVerificationResult.Verified).versionCode)
        assertTrue(validFile.exists())
    }
}
