/** Photo checks and shrinking before upload. willow_be accepts files up to 5 MB. */

const ACCEPTED = ['image/jpeg', 'image/png', 'image/webp'];
const UPLOAD_LIMIT = 4.8 * 1024 * 1024;
const MAX_SIDE = 2048; // the model works at 768×1024, so larger photos only slow the upload
const MIN_SIDE = 256;

export const ACCEPT_ATTR = ACCEPTED.join(',');

function loadImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => resolve({ img, url });
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("That file couldn't be opened as a photo."));
    };
    img.src = url;
  });
}

/**
 * Checks the photo and, when it is very large, scales it down to a JPEG (browsers apply the
 * phone's EXIF rotation when drawing, so the result is upright). Resolves to
 * { file, previewUrl }; the caller revokes previewUrl when done with it.
 */
export async function preparePhoto(file) {
  if (!file) throw new Error('Choose a photo first.');
  if (!ACCEPTED.includes(file.type)) throw new Error('Please choose a JPG, PNG or WebP photo.');

  const { img, url } = await loadImage(file);
  const { naturalWidth: w, naturalHeight: h } = img;

  if (Math.min(w, h) < MIN_SIDE) {
    URL.revokeObjectURL(url);
    throw new Error('This photo is too small. Please use one at least 256 pixels wide.');
  }
  if (file.size <= UPLOAD_LIMIT && Math.max(w, h) <= MAX_SIDE) {
    return { file, previewUrl: url };
  }

  const scale = Math.min(1, MAX_SIDE / Math.max(w, h));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
  URL.revokeObjectURL(url);

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9));
  if (!blob || blob.size > UPLOAD_LIMIT) throw new Error('This photo is too large. Please use one under 5 MB.');
  const resized = new File([blob], (file.name || 'photo').replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' });
  return { file: resized, previewUrl: URL.createObjectURL(resized) };
}
