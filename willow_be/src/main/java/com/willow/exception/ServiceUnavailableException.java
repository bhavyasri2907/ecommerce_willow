package com.willow.exception;

/** A service Willow depends on (e.g. the willow_ai try-on service) is down or busy. Sent as 503. */
public class ServiceUnavailableException extends RuntimeException {
    public ServiceUnavailableException(String message) {
        super(message);
    }
}
