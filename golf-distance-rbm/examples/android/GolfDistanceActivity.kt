/**
 * Golf Flag Distance — DAT Companion App (Android / Kotlin)
 *
 * Minimal example showing how to integrate with the golf-distance-rbm
 * FastAPI server using the Meta Device Access Toolkit (DAT) SDK.
 *
 * Flow:
 *   1. Register app with Ray-Ban Meta glasses via DAT SDK
 *   2. Capture camera frame from glasses
 *   3. POST the JPEG to your golf-distance-rbm server
 *   4. Parse the JSON distance response
 *   5. Announce the distance through the glasses speaker
 *
 * Prerequisites:
 *   - DAT SDK: https://github.com/facebook/meta-wearables-dat-android
 *   - Meta AI app v246+ on phone, glasses on "Supernova Release Stable" firmware
 *   - Developer Mode enabled in Meta AI app
 *   - golf-distance-rbm server running (python -m golf_distance_rbm.server)
 *
 * Add to your app/build.gradle:
 *   implementation "com.meta.wearables:dat-sdk:0.4.0"
 *   implementation "com.squareup.okhttp3:okhttp:4.12.0"
 *   implementation "org.jetbrains.kotlinx:kotlinx-coroutines-android:1.7.3"
 *   implementation "com.google.code.gson:gson:2.10.1"
 */

package com.example.golfdistance

import android.os.Bundle
import android.util.Log
import androidx.appcompat.app.AppCompatActivity
import kotlinx.coroutines.*
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import com.google.gson.Gson
import com.google.gson.annotations.SerializedName
import java.io.IOException

// ---------------------------------------------------------------------------
// Data classes matching the golf-distance-rbm API response
// ---------------------------------------------------------------------------

data class MeasureResponse(
    val ok: Boolean,
    @SerializedName("image_size") val imageSize: ImageSize?,
    val detection: Detection?,
    val distance: Distance?,
    @SerializedName("depth_available") val depthAvailable: Boolean?,
    val timing: Timing?,
    val error: String?
)

data class ImageSize(val width: Int, val height: Int)

data class Detection(
    val found: Boolean,
    @SerializedName("center_x") val centerX: Int,
    @SerializedName("center_y") val centerY: Int,
    val bbox: List<Int>,
    @SerializedName("base_x") val baseX: Int,
    @SerializedName("base_y") val baseY: Int,
    val confidence: Double,
    @SerializedName("height_pixels") val heightPixels: Double,
    val method: String
)

data class Distance(
    @SerializedName("distance_meters") val distanceMeters: Double,
    @SerializedName("distance_yards") val distanceYards: Double,
    val confidence: Double,
    val method: String,
    val details: String
)

data class Timing(
    @SerializedName("detect_ms") val detectMs: Double,
    @SerializedName("depth_ms") val depthMs: Double,
    @SerializedName("total_ms") val totalMs: Double
)

// ---------------------------------------------------------------------------
// Main Activity
// ---------------------------------------------------------------------------

class GolfDistanceActivity : AppCompatActivity() {

    companion object {
        private const val TAG = "GolfDistance"

        // Point this to your golf-distance-rbm server
        // Use your PC's local IP when phone and server are on the same WiFi
        private const val SERVER_URL = "http://192.168.1.100:8000"
    }

    private val client = OkHttpClient.Builder()
        .connectTimeout(10, java.util.concurrent.TimeUnit.SECONDS)
        .readTimeout(120, java.util.concurrent.TimeUnit.SECONDS)  // MiDaS can be slow on CPU
        .build()

    private val gson = Gson()
    private val scope = CoroutineScope(Dispatchers.Main + SupervisorJob())

    // -----------------------------------------------------------------------
    // DAT SDK integration stubs
    //
    // Replace these with actual DAT SDK calls. See:
    // https://wearables.developer.meta.com/docs/develop/
    // https://github.com/facebook/meta-wearables-dat-android
    // -----------------------------------------------------------------------

    /**
     * Step 1: Initialize the DAT SDK and register with glasses.
     *
     * In a real app, use the DAT SDK to:
     *   - Discover and connect to paired Ray-Ban Meta glasses
     *   - Request camera permission from the user (glasses will show C50 confirm)
     *   - Set up the camera stream callback
     */
    private fun initializeDATConnection() {
        Log.i(TAG, "Initializing DAT SDK connection...")

        // TODO: Replace with actual DAT SDK initialization
        // val datClient = DATClient.create(this)
        // datClient.connect { device ->
        //     Log.i(TAG, "Connected to ${device.name}")
        //     startCameraCapture(device)
        // }
    }

    /**
     * Step 2: Capture a single photo from the glasses camera.
     *
     * DAT SDK provides camera frames as raw byte arrays.
     * Foreground mode: uncompressed 420v frames
     * Background mode: HEVC compressed (wait for Key Frame)
     *
     * For a single-shot measurement, capture one frame and POST it.
     */
    private fun captureAndMeasure() {
        Log.i(TAG, "Capturing frame from glasses camera...")

        // TODO: Replace with actual DAT SDK camera capture
        // datClient.capturePhoto { frameData: ByteArray ->
        //     val jpegBytes = encodeToJpeg(frameData)
        //     measureDistance(jpegBytes)
        // }

        // For testing without glasses: use a local test image
        scope.launch(Dispatchers.IO) {
            val testImage = assets.open("test_golf.jpg").readBytes()
            measureDistance(testImage)
        }
    }

    /**
     * Step 3: Send the captured frame to the golf-distance-rbm server.
     */
    private fun measureDistance(jpegBytes: ByteArray) {
        scope.launch(Dispatchers.IO) {
            try {
                val result = postImageToServer(jpegBytes)
                withContext(Dispatchers.Main) {
                    handleMeasureResult(result)
                }
            } catch (e: Exception) {
                Log.e(TAG, "Measurement failed: ${e.message}", e)
                withContext(Dispatchers.Main) {
                    announceViaGlasses("Could not measure distance. Please try again.")
                }
            }
        }
    }

    /**
     * POST image bytes to the server's /api/measure endpoint.
     */
    private fun postImageToServer(jpegBytes: ByteArray): MeasureResponse {
        val requestBody = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart(
                "image",
                "capture.jpg",
                jpegBytes.toRequestBody("image/jpeg".toMediaType())
            )
            .build()

        val request = Request.Builder()
            .url("$SERVER_URL/api/measure")
            .post(requestBody)
            .build()

        Log.i(TAG, "Sending frame to $SERVER_URL/api/measure (${jpegBytes.size} bytes)")

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw IOException("Server returned ${response.code}: ${response.body?.string()}")
            }

            val body = response.body?.string()
                ?: throw IOException("Empty response body")

            Log.d(TAG, "Server response: $body")
            return gson.fromJson(body, MeasureResponse::class.java)
        }
    }

    /**
     * Step 4: Handle the measurement result.
     */
    private fun handleMeasureResult(result: MeasureResponse) {
        if (!result.ok) {
            Log.w(TAG, "Measurement error: ${result.error}")
            announceViaGlasses("Could not measure distance.")
            return
        }

        val detection = result.detection ?: return
        val distance = result.distance ?: return

        if (!detection.found) {
            Log.i(TAG, "No flag detected in frame")
            announceViaGlasses("I can't see the flag. Try pointing towards the green.")
            return
        }

        // Format the distance for voice announcement
        val yards = distance.distanceYards.toInt()
        val confidence = (distance.confidence * 100).toInt()

        val message = when {
            confidence >= 70 -> "Flag is $yards yards away."
            confidence >= 40 -> "Approximately $yards yards to the flag."
            else -> "Roughly $yards yards, but I'm not very confident."
        }

        Log.i(TAG,
            "Flag detected: ${detection.centerX},${detection.centerY} " +
            "confidence=${detection.confidence} — " +
            "$yards yds ($confidence% confidence)"
        )

        announceViaGlasses(message)
        updateUI(yards, confidence, result.timing)
    }

    /**
     * Step 5: Play audio through the glasses speaker via DAT SDK.
     */
    private fun announceViaGlasses(text: String) {
        Log.i(TAG, "Announcing: $text")

        // TODO: Replace with actual DAT SDK audio playback
        // datClient.playTTS(text)
        //
        // Or use the DAT audio stream API for custom audio:
        // datClient.playAudio(ttsEngine.synthesize(text))

        // Fallback: use Android TTS for testing without glasses
        // val tts = TextToSpeech(this) { status ->
        //     if (status == TextToSpeech.SUCCESS) tts.speak(text, QUEUE_FLUSH, null, null)
        // }
    }

    /**
     * Update the companion app UI with measurement results.
     */
    private fun updateUI(yards: Int, confidence: Int, timing: Timing?) {
        // TODO: Update your UI elements
        // binding.distanceText.text = "$yards yards"
        // binding.confidenceBar.progress = confidence
        // binding.timingText.text = "${timing?.totalMs?.toInt()}ms"
        Log.i(TAG, "UI updated: $yards yds, $confidence% confidence")
    }

    // -----------------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------------

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // setContentView(R.layout.activity_golf_distance)

        Log.i(TAG, "Golf Flag Distance Companion App starting")
        Log.i(TAG, "Server: $SERVER_URL")

        initializeDATConnection()
    }

    override fun onDestroy() {
        super.onDestroy()
        scope.cancel()
        // datClient.disconnect()
    }
}
