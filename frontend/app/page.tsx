"use client";

import { ChangeEvent, DragEvent, useRef, useState } from "react";
import Link from "next/link";
import { uploadCropImage, waitForPrediction } from "../lib/api";
import { validateCropImage } from "../lib/imageValidation";

interface PredictionResult {
  prediction_id: string;
  status: string;
  filename?: string;
  crop?: string | null;
  disease?: string | null;
  confidence?: number | null;
  error_code?: string | null;
}

export default function Home() {
  const [selectedImage, setSelectedImage] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisStep, setAnalysisStep] = useState<"idle" | "uploading" | "persisting" | "done">("idle");
  const [isValidating, setIsValidating] = useState(false);
  const [qualityError, setQualityError] = useState<string | null>(null);
  const [predictionResult, setPredictionResult] = useState<PredictionResult | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // Validate and select crop image
  const validateAndSetImage = async (file: File) => {
    setError("");
    setQualityError(null);
    setPredictionResult(null);
    setAnalysisStep("idle");

    const allowedTypes = ["image/jpeg", "image/jpg", "image/png"];
    const maxFileSize = 10 * 1024 * 1024;

    if (!allowedTypes.includes(file.type)) {
      setError(
        "Unsupported file type. Please choose a JPG, JPEG, or PNG image."
      );
      return;
    }

    if (file.size > maxFileSize) {
      setError(
        "Image is too large. Please choose an image smaller than 10 MB."
      );
      return;
    }

    setSelectedImage(file);

    const imageUrl = URL.createObjectURL(file);

    setPreview((oldPreview) => {
      if (oldPreview) {
        URL.revokeObjectURL(oldPreview);
      }

      return imageUrl;
    });

    // Run client-side crop & leaf validation
    setIsValidating(true);
    const validation = await validateCropImage(file);
    setIsValidating(false);

    if (!validation.isValid) {
      setQualityError(validation.error || "The uploaded image appears invalid or blank.");
      setError(validation.error || "Image quality error: Please upload a clear photo of an actual crop leaf.");
    }
  };

  // Handle normal file selection
  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];

    if (file) {
      validateAndSetImage(file);
    }

    event.target.value = "";
  };

  // Handle drag and drop
  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);

    const file = event.dataTransfer.files?.[0];

    if (file) {
      validateAndSetImage(file);
    }
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  // Remove selected image
  const removeImage = () => {
    if (preview) {
      URL.revokeObjectURL(preview);
    }

    setSelectedImage(null);
    setPreview(null);
    setError("");
    setQualityError(null);
    setIsAnalyzing(false);
    setIsValidating(false);
    setAnalysisStep("idle");
    setPredictionResult(null);

    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  // Open file picker
  const openFilePicker = () => {
    fileInputRef.current?.click();
  };

  // Upload image to backend with full API communication
  const handleAnalyze = async () => {
    if (!selectedImage) {
      setError("Please select a crop image first.");
      return;
    }

    if (qualityError) {
      setError("Cannot analyze: The uploaded photo appears to be blank or lacks plant foliage. Please upload a clear photo of an actual crop leaf.");
      return;
    }

    setError("");
    setIsAnalyzing(true);
    setAnalysisStep("uploading");
    setPredictionResult(null);

    try {
      // 1. Dispatch to FastAPI POST /api/v1/predictions
      const result = await uploadCropImage(selectedImage);
      setAnalysisStep("persisting");

      // 2. Poll GET /api/v1/predictions/{id} until inference finishes
      //    (stays "pending" when no trained model is configured on the backend).
      let persisted = null;
      try {
        persisted = await waitForPrediction(result.prediction_id);
      } catch {
        // Status lookup failed; show what the upload response told us.
      }

      setAnalysisStep("done");
      setIsAnalyzing(false);
      setPredictionResult({
        prediction_id: result.prediction_id,
        status: persisted?.status ?? result.status,
        filename: result.filename,
        crop: persisted?.crop ?? null,
        disease: persisted?.disease ?? null,
        confidence: persisted?.confidence ?? null,
        error_code: persisted?.error_code ?? null,
      });
    } catch (err) {
      console.error("Crop image upload failed:", err);
      setIsAnalyzing(false);
      setAnalysisStep("idle");
      setError(
        (err as Error).message ||
          "Unable to communicate with the backend. Please ensure the FastAPI server is running on http://127.0.0.1:8000."
      );
    }
  };

  return (
    <main className="min-h-screen bg-[#f7faf5] text-slate-900">
      {/* Global hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/jpg"
        onChange={handleFileChange}
        className="hidden"
      />

      {/* Navigation */}
      <nav className="sticky top-0 z-20 border-b border-green-100 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-green-600 text-xl font-bold text-white shadow-sm shadow-green-200">
              🌾
            </div>

            <div>
              <h1 className="text-xl font-bold tracking-tight text-green-800">
                Crop Care
              </h1>

              <p className="text-xs text-slate-500">
                Smart crop protection • Group DS-22
              </p>
            </div>
          </div>

          <div className="hidden items-center gap-8 text-sm font-medium md:flex">
            <Link href="/" className="text-green-700 font-semibold">
              Home
            </Link>

            <a
              href="#detect"
              className="text-slate-600 transition hover:text-green-700"
            >
              Disease Detection
            </a>

            <Link
              href="/dashboard#catalogue-explorer"
              className="flex items-center gap-1.5 text-slate-600 transition hover:text-green-700"
            >
              <span>📖</span>
              <span>Disease Library</span>
              <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">15</span>
            </Link>

            <Link
              href="/dashboard"
              className="text-slate-600 transition hover:text-green-700"
            >
              Farmer Dashboard
            </Link>

            <a
              href="#about"
              className="text-slate-600 transition hover:text-green-700"
            >
              About Project
            </a>
          </div>

          <Link
            href="/dashboard"
            className="flex items-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold text-white shadow-sm shadow-green-200 transition hover:bg-green-700"
          >
            <span>🌾</span>
            <span>Farmer Dashboard</span>
          </Link>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="mx-auto grid max-w-7xl items-center gap-12 px-6 py-16 lg:grid-cols-2 lg:py-24">
        <div>
          <div className="mb-5 inline-flex items-center gap-2 rounded-full bg-green-100 px-4 py-2 text-sm font-semibold text-green-800">
            <span>🌾</span>
            AI-powered crop protection platform
          </div>

          <h2 className="max-w-2xl text-5xl font-extrabold leading-tight tracking-tight text-slate-900 md:text-6xl">
            Protect your crops with
            <span className="text-green-600"> smarter detection.</span>
          </h2>

          <p className="mt-6 max-w-xl text-lg leading-8 text-slate-600">
            Upload a clear image of your crop and get AI-powered disease
            detection with real-time weather risk insights, authoritative catalogue protocols, and tailored treatment recommendations.
          </p>

          <div className="mt-8 flex flex-wrap gap-4">
            <a
              href="#detect"
              className="rounded-xl bg-green-600 px-6 py-3.5 font-semibold text-white shadow-lg shadow-green-200 transition hover:bg-green-700"
            >
              Detect Crop Disease 📷
            </a>

            <Link
              href="/dashboard#catalogue-explorer"
              className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-6 py-3.5 font-semibold text-slate-700 transition hover:border-green-200 hover:bg-green-50"
            >
              <span>📖</span>
              <span>Wheat Disease Library</span>
            </Link>
          </div>

          <div className="mt-10 flex flex-wrap gap-6 text-sm text-slate-600">
            <div className="flex items-center gap-2">
              <span className="text-green-600 font-bold">✓</span>
              <span>Fast Leaf Upload</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-green-600 font-bold">✓</span>
              <span>FastAPI & SQLite Integration</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-green-600 font-bold">✓</span>
              <span>15 Wheat Diseases Catalogue</span>
            </div>
          </div>
        </div>

        {/* Hero Card Visual */}
        <div className="rounded-3xl border border-green-100 bg-white p-8 shadow-xl shadow-green-100/50">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-green-50 text-xl">
                🌾
              </span>
              <div>
                <h3 className="font-bold text-slate-900">Diagnosis Overview</h3>
                <p className="text-xs text-slate-400">Jaipur Farm • Sector 4</p>
              </div>
            </div>
            <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
              Live Ready
            </span>
          </div>

          <div className="mt-6 space-y-4">
            <div className="rounded-2xl bg-slate-50 p-4">
              <div className="flex justify-between text-xs font-semibold text-slate-500">
                <span>Wheat Stripe Rust Risk</span>
                <span className="text-amber-600">Moderate Alert</span>
              </div>
              <div className="mt-2 h-2 w-full rounded-full bg-slate-200">
                <div className="h-2 w-3/5 rounded-full bg-amber-500" />
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Persistent dew and 18°C temperature detected by sensor node #SKIT-022.
              </p>
            </div>

            <div className="rounded-2xl bg-green-50/70 p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-green-900">
                  Authoritative Catalogue
                </span>
                <span className="rounded-full bg-green-200 px-2 py-0.5 text-[10px] font-bold text-green-800">
                  PR #4 Active
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-green-800">
                15 wheat pathogens catalogued with scientific chemical actions and organic bio-fungicide protocols.
              </p>
              <Link
                href="/dashboard#catalogue-explorer"
                className="mt-2 inline-flex items-center gap-1 text-xs font-bold text-green-900 hover:underline"
              >
                Browse All 15 Diseases →
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Detection Section */}
      <section id="detect" className="border-t border-green-100 bg-white px-6 py-20">
        <div className="mx-auto max-w-4xl text-center">
          <div className="inline-flex items-center gap-2 rounded-full bg-green-50 px-3.5 py-1.5 text-xs font-semibold text-green-700">
            <span>📷</span>
            Crop Disease Diagnosis Workflow (FR-001)
          </div>

          <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl">
            Upload your wheat leaf image
          </h2>

          <p className="mt-3 text-base text-slate-600">
            Submit an image for AI-driven pathology diagnosis and immediate treatment prescription.
          </p>

          {/* Upload Box */}
          <div className="mt-10">
            {!preview ? (
              <div
                onClick={openFilePicker}
                onDrop={handleDrop}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                className={`flex cursor-pointer flex-col items-center justify-center rounded-3xl border-2 border-dashed p-12 text-center transition ${
                  isDragging
                    ? "border-green-600 bg-green-50/60"
                    : "border-slate-300 bg-slate-50/50 hover:border-green-400 hover:bg-green-50/30"
                }`}
              >
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-white text-3xl shadow-sm">
                  🌾
                </div>

                <h3 className="mt-4 text-lg font-bold text-slate-800">
                  Drag & Drop crop image here
                </h3>

                <p className="mt-1 text-sm text-slate-500">
                  or click anywhere to browse from your device
                </p>

                <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
                  <span>PNG, JPG, or JPEG</span>
                  <span>•</span>
                  <span>Max 10 MB</span>
                </div>
              </div>
            ) : (
              <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-col items-center gap-6 md:flex-row md:items-start">
                  <div className="relative h-64 w-full overflow-hidden rounded-2xl border border-slate-200 bg-slate-100 md:w-72">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={preview}
                      alt="Selected crop leaf preview"
                      className="h-full w-full object-cover"
                    />

                    {/* Pre-validation feedback overlay */}
                    {isValidating && (
                      <div className="absolute inset-0 flex items-center justify-center bg-black/40 text-xs font-semibold text-white backdrop-blur-xs">
                        Validating plant features...
                      </div>
                    )}
                  </div>

                  <div className="flex-1 text-left">
                    <div className="flex items-center justify-between">
                      <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-semibold text-green-800">
                        Leaf Sample Ready
                      </span>

                      <span className="text-xs text-slate-400">
                        Ready for API Dispatch
                      </span>
                    </div>

                    <h4 className="mt-3 text-lg font-bold text-slate-900">
                      {selectedImage?.name}
                    </h4>

                    {/* Client-side quality detection warning */}
                    {qualityError && (
                      <div className="mt-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                        <div className="flex items-center gap-1.5 font-bold">
                          <span>⚠️</span> Pre-Check Warning:
                        </div>
                        <p className="mt-0.5">{qualityError}</p>
                      </div>
                    )}

                    <p className="mt-2 text-sm text-slate-500">
                      {selectedImage
                        ? `${(selectedImage.size / 1024 / 1024).toFixed(2)} MB`
                        : ""}
                    </p>

                    <div className="mt-6 flex flex-col gap-3 sm:flex-row">
                      {/* Change Image */}
                      <button
                        type="button"
                        onClick={openFilePicker}
                        disabled={isAnalyzing || isValidating}
                        className="rounded-xl border border-green-200 bg-white px-5 py-3 font-semibold text-green-700 transition hover:bg-green-50 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Change Image
                      </button>

                      {/* Analyze */}
                      <button
                        type="button"
                        onClick={handleAnalyze}
                        disabled={isAnalyzing || isValidating || !!qualityError}
                        className={`flex items-center justify-center gap-2 rounded-xl px-5 py-3 font-semibold text-white transition ${
                          qualityError
                            ? "cursor-not-allowed bg-slate-400 opacity-60"
                            : "bg-green-600 hover:bg-green-700 disabled:opacity-70"
                        }`}
                      >
                        {isAnalyzing ? (
                          <>
                            <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                            <span>
                              {analysisStep === "uploading"
                                ? "Uploading to FastAPI..."
                                : "Persisting in Database..."}
                            </span>
                          </>
                        ) : isValidating ? (
                          <span>Checking quality...</span>
                        ) : qualityError ? (
                          <span>Upload a real crop image</span>
                        ) : (
                          <span>Analyze Crop 📷</span>
                        )}
                      </button>
                    </div>

                    {/* Remove */}
                    <button
                      type="button"
                      onClick={removeImage}
                      disabled={isAnalyzing || isValidating}
                      className="mt-4 text-left text-sm font-medium text-red-500 transition hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Remove image
                    </button>
                  </div>
                </div>

                {/* Prediction Result Card with Full API Details */}
                {predictionResult && (
                  <div className="mt-6 rounded-2xl border border-emerald-200 bg-white p-6 shadow-sm">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="text-xl">✅</span>
                        <h4 className="font-bold text-slate-900">
                          Communication Established & Request Dispatched
                        </h4>
                      </div>
                      <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
                        Status: {predictionResult.status}
                      </span>
                    </div>

                    <div className="mt-4 rounded-xl border border-slate-200 p-4 text-sm">
                      {predictionResult.status === "completed" && predictionResult.disease ? (
                        <p>
                          <span className="font-semibold text-slate-500">Diagnosis: </span>
                          <span className="font-bold text-slate-900">{predictionResult.disease}</span>
                          {predictionResult.confidence !== null && predictionResult.confidence !== undefined && (
                            <span className="text-slate-600">
                              {" "}({(predictionResult.confidence * 100).toFixed(1)}% confidence)
                            </span>
                          )}
                        </p>
                      ) : predictionResult.status === "failed" ? (
                        <p className="text-red-700">
                          Analysis failed on the server ({predictionResult.error_code || "unknown error"}).
                        </p>
                      ) : (
                        <p className="text-amber-800">
                          Image stored, but no diagnosis yet: the ML model is not connected on the
                          backend, so the prediction is still {predictionResult.status}.
                        </p>
                      )}
                    </div>

                    <div className="mt-4 grid grid-cols-1 gap-3 rounded-xl bg-slate-50 p-4 text-xs sm:grid-cols-2">
                      <div>
                        <span className="font-semibold text-slate-500 block">Prediction UUID:</span>
                        <code className="font-mono text-slate-800 font-bold break-all">
                          {predictionResult.prediction_id}
                        </code>
                      </div>
                      {predictionResult.filename && (
                        <div>
                          <span className="font-semibold text-slate-500 block">Server Storage Filename:</span>
                          <span className="font-mono text-slate-700 break-all">{predictionResult.filename}</span>
                        </div>
                      )}
                    </div>

                    <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
                      <div className="flex items-center gap-2">
                        <Link
                          href="/dashboard#catalogue-explorer"
                          className="rounded-lg border border-green-300 bg-green-50 px-3.5 py-2 text-xs font-bold text-green-900 transition hover:bg-green-100"
                        >
                          📖 Consult Disease Catalogue
                        </Link>
                      </div>
                      <Link
                        href="/dashboard"
                        className="rounded-lg bg-green-700 px-4 py-2 text-xs font-bold text-white transition hover:bg-green-800 shadow-sm"
                      >
                        Open Farmer Dashboard →
                      </Link>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Error Message */}
            {error && (
              <div className="mt-4 flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-600">
                <span>⚠️</span>
                <span>{error}</span>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* About / Features Section */}
      <section id="about" className="bg-[#f7faf5] px-6 py-20">
        <div className="mx-auto max-w-7xl">
          <div className="grid gap-8 md:grid-cols-3">
            <div className="rounded-2xl bg-white p-7 shadow-sm">
              <div className="text-3xl">📷</div>
              <h3 className="mt-5 text-xl font-bold">Simple Upload</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                Farmers can easily upload crop images through a responsive, mobile-optimized interface with client-side quality filters.
              </p>
            </div>

            <div className="rounded-2xl bg-white p-7 shadow-sm">
              <div className="text-3xl">📖</div>
              <h3 className="mt-5 text-xl font-bold">15-Disease Catalogue</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                Live authoritative library providing scientific chemical control protocols and eco-friendly organic remedies.
              </p>
            </div>

            <div className="rounded-2xl bg-white p-7 shadow-sm">
              <div className="text-3xl">🌾</div>
              <h3 className="mt-5 text-xl font-bold">Microclimate Risk</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                Combines micro-climate weather data and soil reports to alert farmers before fungal spore outbreaks occur.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-green-100 bg-white px-6 py-8">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 text-xs text-slate-500 sm:flex-row">
          <p>© 2026 Crop Care • SKIT CSE(DS) Final Year Project Group DS-22</p>
          <p>Guided by Dr. Jyoti Singh • Built with Next.js, FastAPI & SQLite</p>
        </div>
      </footer>
    </main>
  );
}
