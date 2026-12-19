import { useState } from "react";
import { readImageFile } from "../../shared/images.js";

/** Builder reference image slots read in the browser before generation. */
export function useReferenceImages({ busy, setError }) {
  const [images, setImages] = useState([null, null, null, null]);
  const [uploading, setUploading] = useState(0);

  async function upload(file, slot) {
    if (!file || busy) return;
    setUploading((count) => count + 1);
    try {
      const image = await readImageFile(file);
      setImages((previous) => previous.map((item, index) => index === slot ? image : item));
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading((count) => count - 1);
    }
  }

  function remove(slot) {
    setImages((previous) => previous.map((item, index) => index === slot ? null : item));
  }

  return { images, uploading, upload, remove };
}
