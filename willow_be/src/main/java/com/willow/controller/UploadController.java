package com.willow.controller;

import com.willow.service.UploadService;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import java.util.Map;

/** Product photo uploads from the dashboard, stored in Cloudinary. Signed-in sellers only (it sits under /api/seller). */
@RestController
@RequestMapping("/api/seller/uploads")
public class UploadController {

    private final UploadService uploadService;

    public UploadController(UploadService uploadService) {
        this.uploadService = uploadService;
    }

    /** Returns {@code {"url": "https://res.cloudinary.com/..."}}, ready to be saved on a product. */
    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<Map<String, String>> upload(@RequestParam("file") MultipartFile file) {
        String url = uploadService.saveImage(file, UploadService.PRODUCTS_FOLDER);
        return ResponseEntity.status(HttpStatus.CREATED).body(Map.of("url", url));
    }
}
