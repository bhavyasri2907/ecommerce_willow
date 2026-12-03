package com.willow.entity;

/** Where a virtual try-on is in the willow_ai service. SUCCEEDED and FAILED are final. */
public enum TryOnStatus {
    QUEUED,
    RUNNING,
    SUCCEEDED,
    FAILED;

    public boolean isFinished() {
        return this == SUCCEEDED || this == FAILED;
    }
}
