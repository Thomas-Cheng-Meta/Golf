/**
 * Golf Flag Distance — DAT Companion App (iOS / Swift)
 *
 * Complete, ready-to-build iOS app for measuring golf flag distance
 * using Ray-Ban Meta glasses + the golf-distance-rbm backend server.
 *
 * Setup:
 *   1. Create new Xcode project: "GolfDistance" (iOS App, Swift, UIKit)
 *   2. Copy this entire file over the default ViewController.swift
 *   3. Update SERVER_URL below to your PC's IP
 *   4. Add Info.plist entries for App Transport Security (see bottom of file)
 *   5. Build & Run on your iPhone
 *
 * With real Ray-Ban Meta glasses:
 *   6. Add DAT SDK via SPM: https://github.com/facebook/meta-wearables-dat-ios
 *   7. Replace the three // DAT_TODO blocks with real SDK calls
 */

import UIKit
import AVFoundation

// ==========================================================================
// MARK: - Configuration
// ==========================================================================

/// Change this to your Windows PC's IP address (from ipconfig)
let SERVER_URL = "http://192.168.1.220:8000"

// ==========================================================================
// MARK: - API Response Models
// ==========================================================================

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
    let detectMs: Double?
    let depthMs: Double?
    let totalMs: Double?

    enum CodingKeys: String, CodingKey {
        case detectMs = "detect_ms"
        case depthMs = "depth_ms"
        case totalMs = "total_ms"
    }
}

// ==========================================================================
// MARK: - API Client
// ==========================================================================

class GolfDistanceAPIClient {

    let serverURL: String
    private let session: URLSession

    init(serverURL: String) {
        self.serverURL = serverURL
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 120
        config.timeoutIntervalForResource = 120
        self.session = URLSession(configuration: config)
    }

    func healthCheck(completion: @escaping (Bool, String?) -> Void) {
        guard let url = URL(string: "\(serverURL)/") else {
            completion(false, "Invalid URL")
            return
        }
        session.dataTask(with: url) { data, response, error in
            if let error = error {
                completion(false, error.localizedDescription)
                return
            }
            guard let http = response as? HTTPURLResponse, http.statusCode == 200,
                  let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let status = json["status"] as? String,
                  let backend = json["depth_backend"] as? String else {
                completion(false, "Bad response")
                return
            }
            completion(status == "ready", backend)
        }.resume()
    }

    func measureDistance(jpegData: Data, completion: @escaping (Result<MeasureResponse, Error>) -> Void) {
        guard let url = URL(string: "\(serverURL)/api/measure") else {
            completion(.failure(APIError.invalidURL))
            return
        }

        let boundary = "----GolfDistance\(UUID().uuidString)"
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        var body = Data()
        body.append("--\(boundary)\r\n")
        body.append("Content-Disposition: form-data; name=\"image\"; filename=\"capture.jpg\"\r\n")
        body.append("Content-Type: image/jpeg\r\n\r\n")
        body.append(jpegData)
        body.append("\r\n--\(boundary)--\r\n")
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
                let raw = String(data: data, encoding: .utf8) ?? "?"
                print("[API] Decode error: \(error)\nRaw: \(raw)")
                completion(.failure(error))
            }
        }.resume()
    }

    func detectOnly(jpegData: Data, completion: @escaping (Result<MeasureResponse, Error>) -> Void) {
        guard let url = URL(string: "\(serverURL)/api/detect") else {
            completion(.failure(APIError.invalidURL))
            return
        }

        let boundary = "----GolfDistance\(UUID().uuidString)"
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        var body = Data()
        body.append("--\(boundary)\r\n")
        body.append("Content-Disposition: form-data; name=\"image\"; filename=\"capture.jpg\"\r\n")
        body.append("Content-Type: image/jpeg\r\n\r\n")
        body.append(jpegData)
        body.append("\r\n--\(boundary)--\r\n")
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
        case invalidURL, emptyResponse
        var errorDescription: String? {
            switch self {
            case .invalidURL: return "Invalid server URL"
            case .emptyResponse: return "Empty response"
            }
        }
    }
}

// Helper to append strings to Data
extension Data {
    mutating func append(_ string: String) {
        if let data = string.data(using: .utf8) {
            append(data)
        }
    }
}

// ==========================================================================
// MARK: - Main View Controller
// ==========================================================================

class ViewController: UIViewController {

    private let api = GolfDistanceAPIClient(serverURL: SERVER_URL)
    private let synth = AVSpeechSynthesizer()

    // UI
    private let distanceLabel = UILabel()
    private let unitLabel = UILabel()
    private let confidenceLabel = UILabel()
    private let detailsLabel = UILabel()
    private let statusDot = UIView()
    private let statusLabel = UILabel()
    private let measureButton = UIButton(type: .system)
    private let detectOnlyButton = UIButton(type: .system)
    private let usePhoneCameraSwitch = UISwitch()
    private let phoneCameraLabel = UILabel()

    private var imagePicker: UIImagePickerController?

    // State
    private var isConnected = false

    // =======================================================================
    // MARK: - Lifecycle
    // =======================================================================

    override func viewDidLoad() {
        super.viewDidLoad()
        buildUI()
        checkServer()
    }

    // =======================================================================
    // MARK: - UI Construction
    // =======================================================================

    private func buildUI() {
        view.backgroundColor = UIColor { tc in
            tc.userInterfaceStyle == .dark
                ? UIColor(red: 0.05, green: 0.15, blue: 0.05, alpha: 1)
                : UIColor(red: 0.93, green: 0.97, blue: 0.93, alpha: 1)
        }

        // -- Title bar --
        let titleLabel = UILabel()
        titleLabel.text = "Golf Distance"
        titleLabel.font = .systemFont(ofSize: 17, weight: .semibold)
        titleLabel.textAlignment = .center
        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(titleLabel)

        // -- Distance display --
        distanceLabel.text = "--"
        distanceLabel.font = .monospacedDigitSystemFont(ofSize: 96, weight: .bold)
        distanceLabel.textAlignment = .center
        distanceLabel.textColor = .label
        distanceLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(distanceLabel)

        unitLabel.text = "yards"
        unitLabel.font = .systemFont(ofSize: 24, weight: .medium)
        unitLabel.textAlignment = .center
        unitLabel.textColor = .secondaryLabel
        unitLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(unitLabel)

        confidenceLabel.text = "Point at the flag and tap Measure"
        confidenceLabel.font = .systemFont(ofSize: 16, weight: .regular)
        confidenceLabel.textAlignment = .center
        confidenceLabel.textColor = .secondaryLabel
        confidenceLabel.numberOfLines = 0
        confidenceLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(confidenceLabel)

        detailsLabel.text = ""
        detailsLabel.font = .systemFont(ofSize: 13)
        detailsLabel.textAlignment = .center
        detailsLabel.textColor = .tertiaryLabel
        detailsLabel.numberOfLines = 0
        detailsLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(detailsLabel)

        // -- Measure button --
        measureButton.setTitle("  Measure Distance  ", for: .normal)
        measureButton.titleLabel?.font = .systemFont(ofSize: 22, weight: .bold)
        measureButton.backgroundColor = .systemGreen
        measureButton.setTitleColor(.white, for: .normal)
        measureButton.setTitleColor(.lightGray, for: .disabled)
        measureButton.layer.cornerRadius = 16
        measureButton.translatesAutoresizingMaskIntoConstraints = false
        measureButton.addTarget(self, action: #selector(measureTapped), for: .touchUpInside)
        measureButton.isEnabled = false
        view.addSubview(measureButton)

        // -- Detect-only button --
        detectOnlyButton.setTitle("Detect Flag Only (fast)", for: .normal)
        detectOnlyButton.titleLabel?.font = .systemFont(ofSize: 16, weight: .medium)
        detectOnlyButton.setTitleColor(.systemGreen, for: .normal)
        detectOnlyButton.translatesAutoresizingMaskIntoConstraints = false
        detectOnlyButton.addTarget(self, action: #selector(detectOnlyTapped), for: .touchUpInside)
        detectOnlyButton.isEnabled = false
        view.addSubview(detectOnlyButton)

        // -- Phone camera toggle --
        phoneCameraLabel.text = "Use phone camera (test mode)"
        phoneCameraLabel.font = .systemFont(ofSize: 14)
        phoneCameraLabel.textColor = .secondaryLabel
        phoneCameraLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(phoneCameraLabel)

        usePhoneCameraSwitch.isOn = true  // default to phone camera for testing
        usePhoneCameraSwitch.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(usePhoneCameraSwitch)

        // -- Status bar --
        statusDot.backgroundColor = .systemOrange
        statusDot.layer.cornerRadius = 5
        statusDot.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(statusDot)

        statusLabel.text = "Connecting to server..."
        statusLabel.font = .systemFont(ofSize: 13)
        statusLabel.textColor = .secondaryLabel
        statusLabel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(statusLabel)

        // -- Layout --
        NSLayoutConstraint.activate([
            titleLabel.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 8),
            titleLabel.centerXAnchor.constraint(equalTo: view.centerXAnchor),

            distanceLabel.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            distanceLabel.centerYAnchor.constraint(equalTo: view.centerYAnchor, constant: -80),

            unitLabel.topAnchor.constraint(equalTo: distanceLabel.bottomAnchor, constant: -4),
            unitLabel.centerXAnchor.constraint(equalTo: view.centerXAnchor),

            confidenceLabel.topAnchor.constraint(equalTo: unitLabel.bottomAnchor, constant: 12),
            confidenceLabel.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 24),
            confidenceLabel.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -24),

            detailsLabel.topAnchor.constraint(equalTo: confidenceLabel.bottomAnchor, constant: 8),
            detailsLabel.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 24),
            detailsLabel.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -24),

            measureButton.bottomAnchor.constraint(equalTo: detectOnlyButton.topAnchor, constant: -12),
            measureButton.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            measureButton.widthAnchor.constraint(equalToConstant: 280),
            measureButton.heightAnchor.constraint(equalToConstant: 60),

            detectOnlyButton.bottomAnchor.constraint(equalTo: phoneCameraLabel.topAnchor, constant: -20),
            detectOnlyButton.centerXAnchor.constraint(equalTo: view.centerXAnchor),

            usePhoneCameraSwitch.bottomAnchor.constraint(equalTo: statusDot.topAnchor, constant: -16),
            usePhoneCameraSwitch.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -24),

            phoneCameraLabel.centerYAnchor.constraint(equalTo: usePhoneCameraSwitch.centerYAnchor),
            phoneCameraLabel.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 24),

            statusDot.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),
            statusDot.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 24),
            statusDot.widthAnchor.constraint(equalToConstant: 10),
            statusDot.heightAnchor.constraint(equalToConstant: 10),

            statusLabel.centerYAnchor.constraint(equalTo: statusDot.centerYAnchor),
            statusLabel.leadingAnchor.constraint(equalTo: statusDot.trailingAnchor, constant: 8),
        ])
    }

    // =======================================================================
    // MARK: - Server Connection
    // =======================================================================

    private func checkServer() {
        api.healthCheck { [weak self] ok, detail in
            DispatchQueue.main.async {
                self?.isConnected = ok
                self?.measureButton.isEnabled = ok
                self?.detectOnlyButton.isEnabled = ok
                if ok {
                    self?.statusDot.backgroundColor = .systemGreen
                    self?.statusLabel.text = "Connected — \(detail ?? "ready")"
                } else {
                    self?.statusDot.backgroundColor = .systemRed
                    self?.statusLabel.text = "Server unreachable: \(detail ?? SERVER_URL)"
                }
            }
        }
    }

    // =======================================================================
    // MARK: - Capture
    // =======================================================================

    private func getImage(completion: @escaping (Data?) -> Void) {
        if usePhoneCameraSwitch.isOn {
            // Use the iPhone camera (for testing without glasses)
            if UIImagePickerController.isSourceTypeAvailable(.camera) {
                let picker = UIImagePickerController()
                picker.sourceType = .camera
                picker.delegate = self
                self.imagePicker = picker
                self._captureCompletion = completion
                present(picker, animated: true)
            } else {
                // Simulator fallback: generate a synthetic test image
                completion(generateTestImage())
            }
        } else {
            // DAT_TODO: Replace with real DAT SDK camera capture
            //
            // import MetaWearablesDAT
            //
            // datClient.capturePhoto { frame in
            //     completion(frame.jpegData(compressionQuality: 0.85))
            // }
            //
            // For now, fall back to test image:
            completion(generateTestImage())
        }
    }

    private var _captureCompletion: ((Data?) -> Void)?

    private func generateTestImage() -> Data? {
        let renderer = UIGraphicsImageRenderer(size: CGSize(width: 1920, height: 1080))
        let img = renderer.image { ctx in
            UIColor(red: 0.3, green: 0.6, blue: 0.9, alpha: 1).setFill()
            ctx.fill(CGRect(x: 0, y: 0, width: 1920, height: 400))
            UIColor(red: 0.08, green: 0.55, blue: 0.08, alpha: 1).setFill()
            ctx.fill(CGRect(x: 0, y: 400, width: 1920, height: 680))
            UIColor.red.setFill()
            let path = UIBezierPath()
            path.move(to: CGPoint(x: 960, y: 250))
            path.addLine(to: CGPoint(x: 1020, y: 270))
            path.addLine(to: CGPoint(x: 960, y: 290))
            path.close()
            path.fill()
            UIColor.lightGray.setStroke()
            let stick = UIBezierPath()
            stick.move(to: CGPoint(x: 960, y: 250))
            stick.addLine(to: CGPoint(x: 960, y: 650))
            stick.lineWidth = 3
            stick.stroke()
        }
        return img.jpegData(compressionQuality: 0.85)
    }

    // =======================================================================
    // MARK: - Measure / Detect
    // =======================================================================

    @objc private func measureTapped() {
        measureButton.isEnabled = false
        detectOnlyButton.isEnabled = false
        confidenceLabel.text = "Capturing & measuring..."
        confidenceLabel.textColor = .secondaryLabel
        detailsLabel.text = ""

        getImage { [weak self] data in
            guard let data = data else {
                self?.showResult(error: "Could not capture image")
                return
            }
            self?.api.measureDistance(jpegData: data) { result in
                DispatchQueue.main.async {
                    self?.measureButton.isEnabled = true
                    self?.detectOnlyButton.isEnabled = true
                    switch result {
                    case .success(let resp): self?.handleMeasure(resp)
                    case .failure(let err): self?.showResult(error: err.localizedDescription)
                    }
                }
            }
        }
    }

    @objc private func detectOnlyTapped() {
        measureButton.isEnabled = false
        detectOnlyButton.isEnabled = false
        confidenceLabel.text = "Detecting flag..."
        confidenceLabel.textColor = .secondaryLabel
        detailsLabel.text = ""

        getImage { [weak self] data in
            guard let data = data else {
                self?.showResult(error: "Could not capture image")
                return
            }
            self?.api.detectOnly(jpegData: data) { result in
                DispatchQueue.main.async {
                    self?.measureButton.isEnabled = true
                    self?.detectOnlyButton.isEnabled = true
                    switch result {
                    case .success(let resp): self?.handleDetectOnly(resp)
                    case .failure(let err): self?.showResult(error: err.localizedDescription)
                    }
                }
            }
        }
    }

    // =======================================================================
    // MARK: - Result Handling
    // =======================================================================

    private func handleMeasure(_ resp: MeasureResponse) {
        guard resp.ok else {
            showResult(error: resp.error ?? "Server error")
            return
        }

        guard let det = resp.detection, det.found else {
            distanceLabel.text = "--"
            confidenceLabel.text = "No flag detected. Point towards the green."
            confidenceLabel.textColor = .systemOrange
            detailsLabel.text = "detect: \(resp.timing?.detectMs ?? 0)ms"
            speak("I can't see the flag. Try pointing towards the green.")
            return
        }

        let dist = resp.distance!
        let yards = Int(dist.distanceYards)
        let conf = Int(dist.confidence * 100)

        distanceLabel.text = "\(yards)"
        distanceLabel.textColor = conf >= 60 ? .systemGreen :
                                   conf >= 30 ? .systemOrange : .systemRed

        confidenceLabel.text = "\(dist.distanceMeters)m  |  \(conf)% confidence  |  \(dist.method)"
        confidenceLabel.textColor = .secondaryLabel

        let timing = resp.timing
        detailsLabel.text = "detect: \(Int(timing?.detectMs ?? 0))ms  depth: \(Int(timing?.depthMs ?? 0))ms  total: \(Int(timing?.totalMs ?? 0))ms\n\(dist.details)"

        // Announce via glasses speaker (or phone speaker for now)
        let message: String
        switch conf {
        case 70...100: message = "Flag is \(yards) yards away."
        case 40..<70:  message = "Approximately \(yards) yards to the flag."
        default:       message = "Roughly \(yards) yards."
        }
        speak(message)
    }

    private func handleDetectOnly(_ resp: MeasureResponse) {
        guard resp.ok, let det = resp.detection else {
            showResult(error: resp.error ?? "Detection failed")
            return
        }
        if det.found {
            distanceLabel.text = "Found"
            distanceLabel.textColor = .systemGreen
            confidenceLabel.text = "Flag at (\(det.centerX), \(det.centerY))  confidence: \(Int(det.confidence * 100))%"
            confidenceLabel.textColor = .secondaryLabel
            detailsLabel.text = "method: \(det.method)  |  detect: \(Int(resp.timing?.detectMs ?? 0))ms"
            speak("Flag found")
        } else {
            distanceLabel.text = "--"
            distanceLabel.textColor = .label
            confidenceLabel.text = "No flag detected"
            confidenceLabel.textColor = .systemOrange
            detailsLabel.text = "detect: \(Int(resp.timing?.detectMs ?? 0))ms"
        }
    }

    private func showResult(error: String) {
        distanceLabel.text = "--"
        distanceLabel.textColor = .label
        confidenceLabel.text = error
        confidenceLabel.textColor = .systemRed
        detailsLabel.text = ""
        measureButton.isEnabled = isConnected
        detectOnlyButton.isEnabled = isConnected
    }

    // =======================================================================
    // MARK: - Voice Output
    // =======================================================================

    private func speak(_ text: String) {
        // DAT_TODO: Replace with DAT SDK glasses speaker playback
        // datClient.playTTS(text)

        // Fallback: phone speaker via AVSpeechSynthesizer
        let utt = AVSpeechUtterance(string: text)
        utt.rate = AVSpeechUtteranceDefaultSpeechRate
        utt.voice = AVSpeechSynthesisVoice(language: "en-US")
        synth.speak(utt)
    }
}

// ==========================================================================
// MARK: - UIImagePickerController Delegate (phone camera)
// ==========================================================================

extension ViewController: UIImagePickerControllerDelegate, UINavigationControllerDelegate {
    func imagePickerController(_ picker: UIImagePickerController,
                               didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
        picker.dismiss(animated: true)
        if let image = info[.originalImage] as? UIImage,
           let jpeg = image.jpegData(compressionQuality: 0.85) {
            _captureCompletion?(jpeg)
        } else {
            _captureCompletion?(nil)
        }
        _captureCompletion = nil
    }

    func imagePickerControllerDidCancel(_ picker: UIImagePickerController) {
        picker.dismiss(animated: true)
        _captureCompletion?(nil)
        _captureCompletion = nil
        measureButton.isEnabled = isConnected
        detectOnlyButton.isEnabled = isConnected
        confidenceLabel.text = "Cancelled"
    }
}
