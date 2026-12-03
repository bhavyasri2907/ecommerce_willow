package com.willow.service;

import com.cloudinary.Cloudinary;
import com.cloudinary.Uploader;
import com.willow.exception.ServiceUnavailableException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * UploadService against a fake Cloudinary uploader: nothing is uploaded anywhere.
 * (Plain subclasses rather than Mockito, which can't instrument classes on this JDK.)
 */
class UploadServiceTest {

    private static final byte[] PNG = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A, 0, 0};
    private static final byte[] JPG = {(byte) 0xFF, (byte) 0xD8, (byte) 0xFF, (byte) 0xE0, 0, 0};

    /** Records upload/destroy calls; can be told to fail. */
    static class FakeUploader extends Uploader {
        final List<Map<?, ?>> uploads = new ArrayList<>();
        final List<String> destroyed = new ArrayList<>();
        RuntimeException failWith;

        FakeUploader(Cloudinary cloudinary) {
            super(cloudinary, new com.cloudinary.http5.UploaderStrategy());
        }

        @Override
        @SuppressWarnings({"rawtypes", "unchecked"})
        public Map upload(Object file, Map options) {
            if (failWith != null) throw failWith;
            uploads.add(options);
            String id = options.get("folder") + "/" + options.get("public_id");
            return Map.of("secure_url", "https://res.cloudinary.com/demo-cloud/image/upload/v1/" + id + ".jpg",
                    "public_id", id);
        }

        @Override
        @SuppressWarnings("rawtypes")
        public Map destroy(String publicId, Map options) {
            destroyed.add(publicId);
            return Map.of("result", "ok");
        }
    }

    static class FakeCloudinary extends Cloudinary {
        final FakeUploader fake;

        FakeCloudinary(String url) {
            super(url);
            fake = new FakeUploader(this);
        }

        @Override
        public Uploader uploader() {
            return fake;
        }
    }

    private FakeCloudinary cloudinary;
    private UploadService service;

    @BeforeEach
    void setUp() {
        cloudinary = new FakeCloudinary("cloudinary://key123:secret456@demo-cloud");
        service = new UploadService(cloudinary);
    }

    private static MockMultipartFile jpg() {
        return new MockMultipartFile("file", "a.jpg", "image/jpeg", JPG);
    }

    @Test
    void publicImageGoesToItsFolderUnderARandomNameAndReturnsTheSecureUrl() {
        String url = service.saveImage(jpg(), UploadService.PRODUCTS_FOLDER);
        Map<?, ?> o = cloudinary.fake.uploads.get(0);
        assertEquals("willow/products", o.get("folder"));
        assertTrue(o.get("public_id").toString().matches("[0-9a-f-]{36}"));
        assertNull(o.get("type")); // public delivery
        assertTrue(url.startsWith("https://res.cloudinary.com/"));
    }

    @Test
    void nonImagesAreRejectedByTheirBytesNotTheirName() {
        MockMultipartFile fake = new MockMultipartFile("file", "photo.jpg", "image/jpeg", "<html>".getBytes());
        assertThrows(IllegalArgumentException.class, () -> service.saveImage(fake, UploadService.PRODUCTS_FOLDER));
        assertThrows(IllegalArgumentException.class,
                () -> service.saveImage(new MockMultipartFile("file", new byte[0]), UploadService.PRODUCTS_FOLDER));
        assertTrue(cloudinary.fake.uploads.isEmpty());
    }

    @Test
    void tryOnResultsArePrivateAuthenticatedAssets() {
        String publicId = service.savePrivateImage(PNG, UploadService.TRYON_RESULTS_FOLDER, "job-1");
        Map<?, ?> o = cloudinary.fake.uploads.get(0);
        assertEquals("authenticated", o.get("type"));
        assertEquals("job-1", o.get("public_id"));
        assertEquals(true, o.get("overwrite"));
        assertEquals("willow/try-on-results/job-1", publicId);
    }

    @Test
    void privateUrlsAreSigned() {
        String url = service.privateUrl("willow/try-on-results/job-1");
        assertTrue(url.startsWith("https://res.cloudinary.com/demo-cloud/image/authenticated/s--"), url);
        assertTrue(url.contains("/willow/try-on-results/job-1.png"), url);
        assertNull(service.privateUrl(null));
    }

    @Test
    void deletingAPrivateImageCallsCloudinary() {
        service.deletePrivateImage("willow/try-on-results/job-1");
        service.deletePrivateImage(null);
        assertEquals(List.of("willow/try-on-results/job-1"), cloudinary.fake.destroyed);
    }

    @Test
    void missingConfigurationIsAClearError() {
        UploadService unconfigured = new UploadService(new Cloudinary());
        assertThrows(ServiceUnavailableException.class, () -> unconfigured.saveImage(jpg(), "willow/products"));
    }

    @Test
    void uploadFailuresBecomeATryAgainError() {
        cloudinary.fake.failWith = new RuntimeException("network down");
        assertThrows(ServiceUnavailableException.class, () -> service.saveImage(jpg(), "willow/products"));
    }
}
