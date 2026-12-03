package com.willow.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import java.time.Duration;

/** HTTP client for the willow_ai service (virtual try-on). See willow.ai.* in application.properties. */
@Configuration
public class TryOnAiConfig {

    @Bean
    public RestClient tryOnAiRestClient(@Value("${willow.ai.base-url}") String baseUrl,
                                        @Value("${willow.ai.connect-timeout}") Duration connectTimeout,
                                        @Value("${willow.ai.read-timeout}") Duration readTimeout) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(connectTimeout);
        factory.setReadTimeout(readTimeout);
        return RestClient.builder().baseUrl(baseUrl).requestFactory(factory).build();
    }
}
