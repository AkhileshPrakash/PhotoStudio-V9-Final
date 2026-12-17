package com.photostudio.gallery.ui.extras

import com.photostudio.core.model.MediaItem
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

object GeoJsonMapHelper {
    const val MAX_OFFLINE_CACHE_BYTES: Long = 64L * 1024L * 1024L

    fun isValidCoordinate(lat: Double, lon: Double): Boolean {
        if (lat.isNaN() || lon.isNaN() || lat.isInfinite() || lon.isInfinite()) return false
        if (lat == 0.0 && lon == 0.0) return false
        return lat in -90.0..90.0 && lon in -180.0..180.0
    }

    fun buildFeatureCollectionJson(
        locatedItems: List<Pair<MediaItem, Pair<Double, Double>>>,
    ): String {
        val features = buildJsonArray {
            locatedItems.forEach { (item, coords) ->
                val (lat, lon) = coords
                if (isValidCoordinate(lat, lon)) {
                    add(
                        buildJsonObject {
                            put("type", "Feature")
                            put(
                                "geometry",
                                buildJsonObject {
                                    put("type", "Point")
                                    put(
                                        "coordinates",
                                        JsonArray(listOf(JsonPrimitive(lon), JsonPrimitive(lat))),
                                    )
                                },
                            )
                            put(
                                "properties",
                                buildJsonObject {
                                    put("id", item.id)
                                    put("name", item.displayName)
                                    put("lat", lat)
                                    put("lon", lon)
                                },
                            )
                        },
                    )
                }
            }
        }
        val collection: JsonObject = buildJsonObject {
            put("type", "FeatureCollection")
            put("features", features)
        }
        return collection.toString()
    }

    fun buildOfflineGraticuleGeoJson(): String {
        val features = buildJsonArray {
            // Latitude parallels every 15 degrees
            for (lat in -75..75 step 15) {
                add(
                    buildJsonObject {
                        put("type", "Feature")
                        put(
                            "geometry",
                            buildJsonObject {
                                put("type", "LineString")
                                put(
                                    "coordinates",
                                    buildJsonArray {
                                        for (lon in -180..180 step 30) {
                                            add(JsonArray(listOf(JsonPrimitive(lon), JsonPrimitive(lat))))
                                        }
                                    },
                                )
                            },
                        )
                        put(
                            "properties",
                            buildJsonObject {
                                put("kind", if (lat == 0) "equator" else "parallel")
                            },
                        )
                    },
                )
            }
            // Longitude meridians every 15 degrees
            for (lon in -165..180 step 15) {
                add(
                    buildJsonObject {
                        put("type", "Feature")
                        put(
                            "geometry",
                            buildJsonObject {
                                put("type", "LineString")
                                put(
                                    "coordinates",
                                    buildJsonArray {
                                        for (lat in -85..85 step 17) {
                                            add(JsonArray(listOf(JsonPrimitive(lon), JsonPrimitive(lat))))
                                        }
                                    },
                                )
                            },
                        )
                        put(
                            "properties",
                            buildJsonObject {
                                put("kind", if (lon == 0) "prime_meridian" else "meridian")
                            },
                        )
                    },
                )
            }
        }
        return buildJsonObject {
            put("type", "FeatureCollection")
            put("features", features)
        }.toString()
    }

    fun buildMapStyleJson(
        enableOnlineOsmTiles: Boolean,
        mbtilesFilePath: String?,
    ): String {
        val normalizedMbtiles = mbtilesFilePath?.takeIf { it.isNotBlank() }
        return when {
            normalizedMbtiles != null -> """
                {
                  "version": 8,
                  "name": "PhotoStudio Offline MBTiles",
                  "sources": {
                    "local-mbtiles": {
                      "type": "raster",
                      "url": "mbtiles://$normalizedMbtiles",
                      "tileSize": 256
                    }
                  },
                  "layers": [
                    {
                      "id": "background",
                      "type": "background",
                      "paint": { "background-color": "#1c1b18" }
                    },
                    {
                      "id": "mbtiles-layer",
                      "type": "raster",
                      "source": "local-mbtiles"
                    }
                  ]
                }
            """.trimIndent()

            enableOnlineOsmTiles -> """
                {
                  "version": 8,
                  "name": "PhotoStudio OpenStreetMap",
                  "sources": {
                    "osm-tiles": {
                      "type": "raster",
                      "tiles": [
                        "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                      ],
                      "tileSize": 256,
                      "maxzoom": 19,
                      "attribution": "© OpenStreetMap contributors"
                    }
                  },
                  "layers": [
                    {
                      "id": "background",
                      "type": "background",
                      "paint": { "background-color": "#1c1b18" }
                    },
                    {
                      "id": "osm-layer",
                      "type": "raster",
                      "source": "osm-tiles"
                    }
                  ]
                }
            """.trimIndent()

            else -> {
                val graticule = buildOfflineGraticuleGeoJson()
                """
                {
                  "version": 8,
                  "name": "PhotoStudio Offline Grid Canvas",
                  "sources": {
                    "offline-graticule": {
                      "type": "geojson",
                      "data": $graticule
                    }
                  },
                  "layers": [
                    {
                      "id": "background",
                      "type": "background",
                      "paint": { "background-color": "#1c1b18" }
                    },
                    {
                      "id": "offline-graticule-layer",
                      "type": "line",
                      "source": "offline-graticule",
                      "paint": {
                        "line-color": "#453f34",
                        "line-width": 1.0,
                        "line-opacity": 0.75
                      }
                    }
                  ]
                }
                """.trimIndent()
            }
        }
    }
}
