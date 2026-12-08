package dev.traceroot.payments;

import java.time.Duration;
import io.micrometer.core.instrument.MeterRegistry;
import org.apache.hc.client5.http.impl.classic.CloseableHttpClient;
import org.apache.hc.client5.http.impl.classic.HttpClients;
import org.apache.hc.client5.http.impl.io.PoolingHttpClientConnectionManager;
import org.apache.hc.client5.http.impl.io.PoolingHttpClientConnectionManagerBuilder;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.HttpComponentsClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

@Configuration
public class ProviderClientConfig {
    @Bean(destroyMethod = "close")
    public PoolingHttpClientConnectionManager providerPool(MeterRegistry metrics) {
        var pool = PoolingHttpClientConnectionManagerBuilder.create()
            .setMaxConnTotal(2).setMaxConnPerRoute(2).build();
        metrics.gauge("provider.pool.leased", pool, p -> p.getTotalStats().getLeased());
        metrics.gauge("provider.pool.pending", pool, p -> p.getTotalStats().getPending());
        metrics.gauge("provider.pool.available", pool, p -> p.getTotalStats().getAvailable());
        metrics.gauge("provider.pool.max", pool, p -> p.getTotalStats().getMax());
        return pool;
    }
    @Bean(destroyMethod = "close")
    public CloseableHttpClient providerHttpClient(PoolingHttpClientConnectionManager pool) {
        return HttpClients.custom().setConnectionManager(pool).disableAutomaticRetries().build();
    }
    @Bean
    public RestClient providerClient(CloseableHttpClient client,
            @Value("${provider.url:http://provider:8080}") String url) {
        var factory = new HttpComponentsClientHttpRequestFactory(client);
        factory.setConnectTimeout(Duration.ofMillis(500));
        factory.setConnectionRequestTimeout(Duration.ofMillis(100));
        factory.setReadTimeout(Duration.ofMillis(800));
        return RestClient.builder().baseUrl(url).requestFactory(factory).build();
    }
}
