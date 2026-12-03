package com.willow.service;

import com.cloudinary.Cloudinary;
import com.cloudinary.utils.ObjectUtils;
import com.willow.exception.ServiceUnavailableException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.UUID;

/**
 * Stores images in Cloudinary, so they survive redeploys and are served from Cloudinary's CDN.
 *
 * <ul>
 *   <li>Public images (product photos, fit-review photos) are uploaded to a folder and returned as a
 *       secure {@code https://res.cloudinary.com/...} URL, which is what the database stores.</li>
 *   <li>Private images (virtual try-on results: a shopper's own photo) are uploaded as
 *       <em>authenticated</em> assets. Cloudinary only serves them through a signed URL that this
 *       backend generates for the shopper who owns them; the database stores only the public ID.</li>
 * </ul>
 *
 * Only JPG, PNG and WebP are accepted, judged by the file's own bytes, never by its name or the
 * content type the browser sent. Credentials come from {@code CLOUDINARY_*} settings (see CloudinaryConfig).
 */
@Service
public class UploadService {

    /** Where public images go in Cloudinary. */
    public static final String PRODUCTS_FOLDER = "willow/products";
    public static final String FIT_REVIEWS_FOLDER = "willow/fit-reviews";
    /** Private: try-on results, delivered only through signed URLs. */
    public static final String TRYON_RESULTS_FOLDER = "willow/try-on-results";

    private static final Logger log = LoggerFactory.getLogger(UploadService.class);
    private static final String AUTHENTICATED = "authenticated";

    private final Cloudinary cloudinary;

    public UploadService(Cloudinary cloudinary) {
        this.cloudinary = cloudinary;
    }

    /**
     * Uploads a public image (JPG, PNG or WebP) into {@code folder} under a new random name and returns
     * its secure Cloudinary URL.
     */
    public String saveImage(MultipartFile file, String folder) {
        if (file == null || file.isEmpty()) throw new IllegalArgumentException("Choose an image to upload");
        byte[] bytes;
        try {
            bytes = file.getBytes();
        } catch (IOException e) {
            throw new IllegalArgumentException("Could not read the uploaded image");
        }
        if (imageExtension(bytes) == null) {
            throw new IllegalArgumentException("Only JPG, PNG or WebP images can be uploaded");
        }
        Map<?, ?> result = upload(bytes, ObjectUtils.asMap(
                "folder", folder,
                "public_id", UUID.randomUUID().toString(),
                "resource_type", "image",
                "overwrite", false));
        return (String) result.get("secure_url");
    }

    /**
     * Uploads a private image (e.g. a try-on result) as an authenticated asset and returns its public ID,
     * to be turned into a signed URL with {@link #privateUrl(String)}. Re-uploading the same
     * {@code name} replaces it, so a retried save never leaves duplicates.
     */
    public String savePrivateImage(byte[] bytes, String folder, String name) {
        if (bytes == null || imageExtension(bytes) == null) {
            throw new IllegalArgumentException("Only JPG, PNG or WebP images can be stored");
        }
        Map<?, ?> result = upload(bytes, ObjectUtils.asMap(
                "folder", folder,
                "public_id", name,
                "type", AUTHENTICATED,
                "resource_type", "image",
                "overwrite", true,
                "invalidate", true));
        return (String) result.get("public_id");
    }

    /** A signed HTTPS URL for a private image; without the signature Cloudinary refuses to serve it. */
    public String privateUrl(String publicId) {
        if (publicId == null || publicId.isBlank()) return null;
        return cloudinary.url()
                .type(AUTHENTICATED)
                .resourceType("image")
                .secure(true)
                .signed(true)
                .format("png")
                .generate(publicId);
    }

    /** Deletes a private image; failures are logged, never thrown (the database row goes regardless). */
    public void deletePrivateImage(String publicId) {
        if (publicId == null || publicId.isBlank()) return;
        try {
            cloudinary.uploader().destroy(publicId, ObjectUtils.asMap(
                    "type", AUTHENTICATED, "resource_type", "image", "invalidate", true));
        } catch (Exception e) {
            log.warn("Could not delete image {} from Cloudinary", publicId, e);
        }
    }

    private Map<?, ?> upload(byte[] bytes, Map<?, ?> options) {
        if (cloudinary.config.cloudName == null || cloudinary.config.cloudName.isBlank()) {
            throw new ServiceUnavailableException("Image storage is not configured (set the CLOUDINARY_* settings)");
        }
        try {
            return cloudinary.uploader().upload(bytes, options);
        } catch (IOException | RuntimeException e) {
            log.warn("Cloudinary upload failed", e);
            throw new ServiceUnavailableException("Couldn't store the image right now. Please try again.");
        }
    }

    /** ".jpg", ".png" or ".webp" judged by the file signature; null for anything else. */
    static String imageExtension(byte[] b) {
        if (b.length >= 3 && (b[0] & 0xFF) == 0xFF && (b[1] & 0xFF) == 0xD8 && (b[2] & 0xFF) == 0xFF) return ".jpg";
        if (b.length >= 8 && (b[0] & 0xFF) == 0x89 && b[1] == 'P' && b[2] == 'N' && b[3] == 'G') return ".png";
        if (b.length >= 12
                && "RIFF".equals(new String(b, 0, 4, StandardCharsets.US_ASCII))
                && "WEBP".equals(new String(b, 8, 4, StandardCharsets.US_ASCII))) return ".webp";
        return null;
    }
}
