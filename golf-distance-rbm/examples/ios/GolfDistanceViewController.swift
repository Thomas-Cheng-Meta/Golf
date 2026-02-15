/**
 * Golf Flag Distance — DAT Companion App (iOS / Swift)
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
 *   - DAT SDK: https://github.com/facebook/meta-wearables-dat-ios
 *   - Meta AI app v246+ on phone, glasses on "Supernova Release Stable" firmware
 *   - Developer Mode enabled in Meta AI app
 *   - golf-distance-rbm server running (python -m golf_distance_rbm.server)
 *
 * Add via Swift Package Manager or CocoaPods:
 *   .package(url: "https://github.com/facebook/meta-wearables-dat-ios", from: "0.4.0")
 */

import Foundation
import UIKit
import AVFoundation

// MARK: - API Response Models

struct MeasureResponse: Codable {
    let ok: Bool
    let imageSize: ImageSize?
    let detection: Detection?
    let distance: DistanceResult?
    let depthAvailable: Bool?
    let timing: Timing?
    let error: String?

    enum CodingKeys: String, CodingKey {
        case ok, detection, distance, timing, error
        case imageSize = "image_size"
        case depthAvailable = "depth_available"
    }
}

struct ImageSize: Codable {
    let width: Int
    let height: Int
}

struct Detection: Codable {
    let found: Bool
    let centerX: Int
    let centerY: Int
    let bbox: [Int]
    let baseX: Int
    let baseY: Int
    let confidence: Double
    let heightPixels: Double
    let method: String

    enum CodingKeys: String, CodingKey {
        case found, bbox, confidence, method
        case centerX = "center_x"
        case centerY = "center_y"
        case baseX = "base_x"
        case baseY = "base_y"
        case heightPixels = "height_pixels"
    }
}

struct DistanceResult: Codable {
    let distanceMeters: Double
    let distanceYards: Double
    let confidence: Double
    let method: String
    let details: String

    enum CodingKeys: String, CodingKey {
        case confidence, method, details
        case distanceMeters = "distance_meters"
        case distanceYards = "distance_yards"
    }
}

struct Timing: Codable {
    let detectMs: Double
    let depthMs: Double
    let totalMs: Double

    enum CodingKeys: String, CodingKey {
        case detectMs = "detect_ms"
        case depthMs = "depth_ms"
        case totalMs = "total_ms"
    }
}

// MARK: - API Client

class GolfDistanceAPIClient {
    /// Point this to your golf-distance-rbm server.
    /// Use your PC's local IP when phone and server are on the same WiFi.
    let serverURL: String

    private let session: URLSession

    init(serverURL: String = "http://192.168.1.100:8000") {
        self.serverURL = serverURL

        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 120  // MiDaS can be slow on CPU
        config.timeoutIntervalForResource = 120
        self.session = URLSession(configuration: config)
    }

    /// Check if the server is reachable and ready.
    func healthCheck(completion: @escaping (Bool) -> Void) {
        guard let url = URL(string: "\(serverURL)/health") else {
            completion(false)
            return
        }

        session.dataTask(with: url) { data, response, error in
            guard let httpResponse = response as? HTTPURLResponse,
                  httpResponse.statusCode == 200 else {
                completion(false)
                return
            }
            completion(true)
        }.resume()
    }

    /// POST a JPEG image to /api/measure and get a full distance measurement.
    func measureDistance(jpegData: Data, completion: @escaping (Result<MeasureResponse, Error>) -> Void) {
        guard let url = URL(string: "\(serverURL)/api/measure") else {
            completion(.failure(APIError.invalidURL))
            return
        }

        let boundary = "----GolfDistanceBoundary\(UUID().uuidString)"
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"image\"; filename=\"capture.jpg\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: image/jpeg\r\n\r\n".data(using: .utf8)!)
        body.append(jpegData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        request.httpBody = body

        print("[GolfDistance] Sending \(jpegData.count) bytes to \(serverURL)/api/measure")

        session.dataTask(with: request) { data, response, error in
            if let error = error {
                completion(.failure(error))
                return
            }

            guard let data = data else {
                completion(.failure(APIError.emptyResponse))
                return
            }

            do {
                let result = try JSONDecoder().decode(MeasureResponse.self, from: data)
                completion(.success(result))
            } catch {
                completion(.failure(error))
            }
        }.resume()
    }

    /// POST a JPEG image to /api/detect for fast flag detection only (no depth).
    func detectFlag(jpegData: Data, completion: @escaping (Result<MeasureResponse, Error>) -> Void) {
        guard let url = URL(string: "\(serverURL)/api/detect") else {
            completion(.failure(APIError.invalidURL))
            return
        }

        let boundary = "----GolfDistanceBoundary\(UUID().uuidString)"
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"image\"; filename=\"capture.jpg\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: image/jpeg\r\n\r\n".data(using: .utf8)!)
        body.append(jpegData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        request.httpBody = body

        session.dataTask(with: request) { data, response, error in
            if let error = error {
                completion(.failure(error))
                return
            }

            guard let data = data else {
                completion(.failure(APIError.emptyResponse))
                return
            }

            do {
                let result = try JSONDecoder().decode(MeasureResponse.self, from: data)
                completion(.success(result))
            } catch {
                completion(.failure(error))
            }
        }.resume()
    }

    enum APIError: Error, LocalizedError {
        case invalidURL
        case emptyResponse

        var errorDescription: String? {
            switch self {
            case .invalidURL: return "Invalid server URL"
            case .emptyResponse: return "Empty response from server"
            }
        }
    }
}

// MARK: - Main View Controller

class GolfDistanceViewController: UIViewController {

    private let apiClient = GolfDistanceAPIClient()
    private let speechSynthesizer = AVSpeechSynthesizer()

    // UI elements (create via Storyboard or programmatically)
    private let distanceLabel = UILabel()
    private let confidenceLabel = UILabel()
    private let statusLabel = UILabel()
    private let measureButton = UIButton(type: .system)

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        setupUI()
        checkServerConnection()
    }

    private func setupUI() {
        view.backgroundColor = .systemBackground
        title = "Golf Distance"

        // Distance label (large, centered)
        distanceLabel.font = .systemFont(ofSize: 72, weight: .bold)
        distanceLabel.textAlignment = .center
        distanceLabel.text = "-- yds"
        distanceLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(distanceLabel)

        // Confidence label
        confidenceLabel.font = .systemFont(ofSize: 18, weight: .medium)
        confidenceLabel.textAlignment = .center
        confidenceLabel.textColor = .secondaryLabel
        confidenceLabel.text = "Point at the flag and tap Measure"
        confidenceLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(confidenceLabel)

        // Status label
        statusLabel.font = .systemFont(ofSize: 14)
        statusLabel.textAlignment = .center
        statusLabel.textColor = .tertiaryLabel
        statusLabel.text = "Connecting to server..."
        statusLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(statusLabel)

        // Measure button
        measureButton.setTitle("Measure Distance", for: .normal)
        measureButton.titleLabel?.font = .systemFont(ofSize: 20, weight: .semibold)
        measureButton.backgroundColor = .systemGreen
        measureButton.setTitleColor(.white, for: .normal)
        measureButton.layer.cornerRadius = 12
        measureButton.translatesAutoresizingMaskIntoConstraints = false
        measureButton.addTarget(self, action: #selector(measureTapped), for: .touchUpInside)
        view.addSubview(measureButton)

        NSLayoutConstraint.activate([
            distanceLabel.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            distanceLabel.centerYAnchor.constraint(equalTo: view.centerYAnchor, constant: -60),

            confidenceLabel.topAnchor.constraint(equalTo: distanceLabel.bottomAnchor, constant: 8),
            confidenceLabel.centerXAnchor.constraint(equalTo: view.centerXAnchor),

            statusLabel.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -16),
            statusLabel.centerXAnchor.constraint(equalTo: view.centerXAnchor),

            measureButton.bottomAnchor.constraint(equalTo: statusLabel.topAnchor, constant: -24),
            measureButton.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            measureButton.widthAnchor.constraint(equalToConstant: 240),
            measureButton.heightAnchor.constraint(equalToConstant: 56),
        ])
    }

    // MARK: - Server Connection

    private func checkServerConnection() {
        apiClient.healthCheck { [weak self] isReachable in
            DispatchQueue.main.async {
                if isReachable {
                    self?.statusLabel.text = "Server connected (\(self?.apiClient.serverURL ?? ""))"
                    self?.statusLabel.textColor = .systemGreen
                    self?.measureButton.isEnabled = true
                } else {
                    self?.statusLabel.text = "Server unreachable — start with: python -m golf_distance_rbm.server"
                    self?.statusLabel.textColor = .systemRed
                    self?.measureButton.isEnabled = false
                }
            }
        }
    }

    // MARK: - Capture & Measure

    @objc private func measureTapped() {
        measureButton.isEnabled = false
        confidenceLabel.text = "Measuring..."

        captureFrameFromGlasses { [weak self] jpegData in
            guard let jpegData = jpegData else {
                self?.showError("Could not capture frame from glasses")
                return
            }

            self?.apiClient.measureDistance(jpegData: jpegData) { result in
                DispatchQueue.main.async {
                    self?.measureButton.isEnabled = true

                    switch result {
                    case .success(let response):
                        self?.handleResult(response)
                    case .failure(let error):
                        self?.showError("Measurement failed: \(error.localizedDescription)")
                    }
                }
            }
        }
    }

    /// Capture a frame from Ray-Ban Meta glasses via DAT SDK.
    private func captureFrameFromGlasses(completion: @escaping (Data?) -> Void) {
        // TODO: Replace with actual DAT SDK camera capture
        //
        // import MetaWearablesDAT
        //
        // datClient.capturePhoto { frame in
        //     let jpegData = frame.jpegData(compressionQuality: 0.85)
        //     completion(jpegData)
        // }

        // For testing without glasses: generate a simple test image
        let renderer = UIGraphicsImageRenderer(size: CGSize(width: 1920, height: 1080))
        let testImage = renderer.image { ctx in
            // Sky
            UIColor(red: 0.3, green: 0.6, blue: 0.9, alpha: 1.0).setFill()
            ctx.fill(CGRect(x: 0, y: 0, width: 1920, height: 400))

            // Fairway
            UIColor(red: 0.1, green: 0.55, blue: 0.1, alpha: 1.0).setFill()
            ctx.fill(CGRect(x: 0, y: 400, width: 1920, height: 680))

            // Red flag
            UIColor.red.setFill()
            let flagPath = UIBezierPath()
            flagPath.move(to: CGPoint(x: 960, y: 250))
            flagPath.addLine(to: CGPoint(x: 1020, y: 270))
            flagPath.addLine(to: CGPoint(x: 960, y: 290))
            flagPath.close()
            flagPath.fill()

            // Flagstick
            UIColor.lightGray.setStroke()
            let stickPath = UIBezierPath()
            stickPath.move(to: CGPoint(x: 960, y: 250))
            stickPath.addLine(to: CGPoint(x: 960, y: 650))
            stickPath.lineWidth = 3
            stickPath.stroke()
        }

        completion(testImage.jpegData(compressionQuality: 0.85))
    }

    // MARK: - Result Handling

    private func handleResult(_ response: MeasureResponse) {
        guard response.ok else {
            showError(response.error ?? "Unknown error")
            return
        }

        guard let detection = response.detection, detection.found else {
            distanceLabel.text = "-- yds"
            confidenceLabel.text = "No flag detected. Try pointing towards the green."
            announceViaGlasses("I can't see the flag. Try pointing towards the green.")
            return
        }

        guard let distance = response.distance else { return }

        let yards = Int(distance.distanceYards)
        let confidence = Int(distance.confidence * 100)

        // Update UI
        distanceLabel.text = "\(yards) yds"
        confidenceLabel.text = "\(distance.distanceMeters)m | \(confidence)% confidence | \(response.timing?.totalMs ?? 0)ms"

        // Color-code by confidence
        distanceLabel.textColor = confidence >= 60 ? .systemGreen :
                                  confidence >= 30 ? .systemOrange : .systemRed

        // Announce via glasses speaker
        let message: String
        switch confidence {
        case 70...100:
            message = "Flag is \(yards) yards away."
        case 40..<70:
            message = "Approximately \(yards) yards to the flag."
        default:
            message = "Roughly \(yards) yards, but I'm not very confident."
        }

        announceViaGlasses(message)
    }

    /// Play audio through glasses speaker via DAT SDK.
    private func announceViaGlasses(_ text: String) {
        print("[GolfDistance] Announcing: \(text)")

        // TODO: Replace with actual DAT SDK audio playback
        // datClient.playTTS(text)

        // Fallback: use iOS AVSpeechSynthesizer for testing
        let utterance = AVSpeechUtterance(string: text)
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate
        utterance.voice = AVSpeechSynthesisVoice(language: "en-US")
        speechSynthesizer.speak(utterance)
    }

    private func showError(_ message: String) {
        distanceLabel.text = "-- yds"
        confidenceLabel.text = message
        confidenceLabel.textColor = .systemRed
        measureButton.isEnabled = true
    }
}
