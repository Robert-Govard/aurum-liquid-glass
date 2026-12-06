import type { TurnoverPhotoInput } from "@/types";

/** Longest side of an uploaded photo, in pixels: sharp on a phone screen,
 * yet only a few hundred KB as JPEG. */
const MAX_SIDE = 1600;
const JPEG_QUALITY = 0.85;

async function loadImage(file: File): Promise<CanvasImageSource & { width: number; height: number }> {
  // createImageBitmap applies the EXIF rotation of phone photos.
  if (typeof createImageBitmap === "function") {
    try {
      return await createImageBitmap(file, { imageOrientation: "from-image" });
    } catch {
      // Fall through to <img>, which some browsers decode more formats with.
    }
  }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

function toBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

/** Turns a picked image file into an upload payload: scaled down so its
 * longest side is at most MAX_SIDE and re-encoded as JPEG. */
export async function prepareImage(file: File): Promise<TurnoverPhotoInput> {
  const image = await loadImage(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height));
  const width = Math.max(1, Math.round(image.width * scale));
  const height = Math.max(1, Math.round(image.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Canvas is not available");
  // JPEG has no transparency: paint white under transparent PNGs.
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, width, height);
  context.drawImage(image, 0, 0, width, height);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
  if (!blob) throw new Error("Could not encode the image");
  return { content_type: "image/jpeg", data: await toBase64(blob) };
}
