// Screenshots, camera, microphone and read-aloud.

import { speak, transcribe } from "./api.js";
import { setIcon } from "./icons.js";

const $ = (id) => document.getElementById(id);
const MAX_IMAGE_BYTES = 5_000_000;
const MAX_RECORDING_MS = 60_000;

let imageData = null;
let cameraStream = null;
let recorder = null;

export const getImageData = () => imageData;

export function clearImage() {
  imageData = null;
  $("preview").hidden = true;
  $("image").value = "";
}

function setImage(file, notify) {
  if (!file) return;
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > MAX_IMAGE_BYTES) {
    notify("Please use a PNG, JPEG or WebP image under 5 MB.");
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    imageData = reader.result;
    $("thumbnail").src = imageData;
    $("preview").hidden = false;
  };
  reader.readAsDataURL(file);
}

export function initImage(notify) {
  $("attach").addEventListener("click", () => $("image").click());
  $("image").addEventListener("change", (event) => setImage(event.target.files[0], notify));
  $("removeImage").addEventListener("click", clearImage);
}

export function initCamera(notify) {
  const stop = () => {
    cameraStream?.getTracks().forEach((track) => track.stop());
    cameraStream = null;
    $("video").hidden = true;
    $("cameraActions").hidden = true;
  };

  $("camera").addEventListener("click", async () => {
    try {
      cameraStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      $("video").srcObject = cameraStream;
      $("video").hidden = false;
      $("cameraActions").hidden = false;
    } catch (error) {
      notify(`Camera unavailable: ${error.message}`);
    }
  });
  $("closeCamera").addEventListener("click", stop);
  $("snap").addEventListener("click", () => {
    const video = $("video");
    const canvas = $("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => blob && setImage(new File([blob], "camera.jpg", { type: "image/jpeg" }), notify),
      "image/jpeg",
      0.85,
    );
    stop();
  });
}

export function initMic(onText, notify) {
  const button = $("mic");

  const finish = () => {
    setIcon(button, "mic");
    button.setAttribute("aria-label", "Speak your question");
    button.title = "Speak";
    button.classList.remove("recording");
  };

  button.addEventListener("click", async () => {
    if (recorder && recorder.state === "recording") {
      recorder.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [];
      recorder = new MediaRecorder(stream);
      const timer = setTimeout(() => recorder?.state === "recording" && recorder.stop(), MAX_RECORDING_MS);

      recorder.ondataavailable = (event) => chunks.push(event.data);
      recorder.onstop = async () => {
        clearTimeout(timer);
        stream.getTracks().forEach((track) => track.stop());
        finish();
        button.disabled = true;
        setIcon(button, "spinner");
        try {
          onText(await transcribe(new Blob(chunks, { type: recorder.mimeType || "audio/webm" })));
        } catch (error) {
          notify(error.message);
        } finally {
          button.disabled = false;
          finish();
        }
      };
      recorder.start();
      setIcon(button, "stop");
      button.setAttribute("aria-label", "Stop recording");
      button.title = "Stop recording";
      button.classList.add("recording");
    } catch (error) {
      notify(`Microphone unavailable: ${error.message}`);
    }
  });
}

/**
 * Read-aloud for the buttons under an answer. Click once to start, click again to stop. Only one
 * answer is read at a time; starting another stops the first.
 * Returns speak(text, setState) with setState("loading" | "playing" | "") to update the button.
 */
export function createSpeaker(notify) {
  let current = null; // { audio, setState }

  const stop = () => {
    if (!current) return;
    current.audio?.pause();
    current.setState("");
    current = null;
  };

  async function toggle(text, setState) {
    const sameButton = current?.setState === setState;
    stop();
    if (sameButton) return;
    const entry = { audio: null, setState };
    current = entry;
    setState("loading");
    try {
      const url = URL.createObjectURL(await speak(text));
      if (current !== entry) {
        URL.revokeObjectURL(url); // stopped while it was loading
        return;
      }
      const audio = new Audio(url);
      entry.audio = audio;
      audio.onended = audio.onerror = () => {
        URL.revokeObjectURL(url);
        if (current === entry) stop();
      };
      await audio.play();
      if (current === entry) setState("playing");
    } catch (error) {
      if (current === entry) stop();
      notify(error.message);
    }
  }

  toggle.stop = stop;
  return toggle;
}
