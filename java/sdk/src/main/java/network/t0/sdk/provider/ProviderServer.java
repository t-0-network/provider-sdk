package network.t0.sdk.provider;

import network.t0.sdk.common.Messages;
import io.grpc.BindableService;
import io.grpc.Server;
import io.grpc.ServerInterceptors;
import io.grpc.ServerServiceDefinition;
import io.grpc.netty.shaded.io.grpc.netty.NettyServerBuilder;
import io.grpc.health.v1.HealthGrpc;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.Closeable;
import java.time.Duration;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * A gRPC server that handles requests from the T-0 Network with automatic signature verification.
 *
 * <p>The server verifies the signature of each request from the T-0 Network and validates the
 * request against its protovalidate rules before passing it to the provider's service
 * implementation. A request that breaks a rule is refused with INVALID_ARGUMENT
 * {@code "request validation failed: <field path>: <message>"}. Responses are validated too
 * ({@link ResponseValidationInterceptor}).
 *
 * <p>Example usage:
 * <pre>{@code
 * ProviderServiceGrpc.ProviderServiceImplBase serviceImpl = new MyProviderService();
 *
 * ProviderServer server = ProviderServer.create(8080, networkPublicKeyHex)
 *     .withService(serviceImpl)
 *     .start();
 *
 * // Or use the convenience method for single-service servers:
 * ProviderServer server = ProviderServer.startWith(8080, networkPublicKeyHex, serviceImpl);
 *
 * server.awaitTermination();
 * }</pre>
 *
 */
public final class ProviderServer implements Closeable {

    /**
     * The largest request body a provider server accepts unless {@link Builder#withMaxBodySize}
     * sets another: the whole HTTP body of a unary call, its gRPC prefix included.
     */
    public static final int DEFAULT_MAX_BODY_SIZE = 10 * 1024 * 1024; // 10 MiB

    /**
     * How far {@code X-Signature-Timestamp} may be from the server's clock, either way. Fixed: no
     * option changes it.
     */
    public static final Duration TIMESTAMP_WINDOW = Duration.ofSeconds(60);

    private static final int GRPC_PREFIX_SIZE = 5;

    private static final Logger log = LoggerFactory.getLogger(ProviderServer.class);

    private final Server server;

    private ProviderServer(Server server) {
        this.server = server;
    }

    /**
     * Creates a new builder for ProviderServer with required parameters.
     *
     * @param port             the port to listen on (use 0 for any available port)
     * @param networkPublicKey the T-0 Network public key in hex (compressed or uncompressed, optional 0x prefix)
     * @return a new Builder instance
     * @throws IllegalArgumentException if port is out of range, or networkPublicKey is missing or malformed
     *                                  (surrounding whitespace is stripped)
     */
    public static Builder create(int port, String networkPublicKey) {
        return new Builder(port, networkPublicKey);
    }

    /**
     * Convenience method to create and start a server with a single service.
     *
     * @param port             the port to listen on (use 0 for any available port)
     * @param networkPublicKey the T-0 Network public key in hex (compressed or uncompressed, optional 0x prefix)
     * @param service          the ProviderService implementation
     * @return the started ProviderServer
     * @throws IOException              if the server fails to start
     * @throws IllegalArgumentException if any parameter is invalid
     */
    public static ProviderServer startWith(int port, String networkPublicKey, BindableService service) throws IOException {
        return create(port, networkPublicKey)
                .withService(service)
                .start();
    }

    /**
     * Returns the port the server is listening on.
     *
     * @return the port number
     */
    public int getPort() {
        return server.getPort();
    }

    /**
     * Initiates an orderly shutdown of the server.
     * Existing RPCs will continue, but new RPCs will be rejected.
     */
    public void shutdown() {
        server.shutdown();
    }

    /**
     * Initiates a forceful shutdown of the server.
     * All RPCs will be cancelled immediately.
     */
    public void shutdownNow() {
        server.shutdownNow();
    }

    /**
     * Waits for the server to become terminated.
     *
     * @return this server instance for chaining
     * @throws InterruptedException if interrupted while waiting
     */
    public ProviderServer awaitTermination() throws InterruptedException {
        server.awaitTermination();
        return this;
    }

    /**
     * Waits for the server to become terminated with a timeout.
     *
     * @param timeout the maximum time to wait
     * @param unit    the time unit
     * @return true if the server terminated, false if the timeout was reached
     * @throws InterruptedException if interrupted while waiting
     */
    public boolean awaitTermination(long timeout, TimeUnit unit) throws InterruptedException {
        return server.awaitTermination(timeout, unit);
    }

    /**
     * Returns true if the server has been shut down.
     *
     * @return true if shut down
     */
    public boolean isShutdown() {
        return server.isShutdown();
    }

    /**
     * Returns true if the server has terminated.
     *
     * @return true if terminated
     */
    public boolean isTerminated() {
        return server.isTerminated();
    }

    /**
     * Returns the underlying gRPC Server for advanced use cases.
     *
     * @return the underlying Server
     */
    public Server getServer() {
        return server;
    }

    @Override
    public void close() {
        shutdown();
        try {
            if (!awaitTermination(5, TimeUnit.SECONDS)) {
                shutdownNow();
                awaitTermination(5, TimeUnit.SECONDS);
            }
        } catch (InterruptedException e) {
            shutdownNow();
            Thread.currentThread().interrupt();
        }
    }

    /**
     * Builder for creating a ProviderServer with fluent API.
     */
    public static final class Builder {

        private final int port;
        private final String networkPublicKey;
        private final List<BindableService> services = new ArrayList<>();
        private int maxBodySize = DEFAULT_MAX_BODY_SIZE;
        private int maxInboundMetadataSize = 8192; // 8KB default
        private long handshakeTimeout = 120;
        private TimeUnit handshakeTimeoutUnit = TimeUnit.SECONDS;
        private String sdkVersion;
        private Logger sdkLogger = LoggerFactory.getLogger(ResponseValidationInterceptor.class);

        private Builder(int port, String networkPublicKey) {
            if (port < 0 || port > 65535) {
                throw new IllegalArgumentException(Messages.PORT_NOT_VALID);
            }
            // Fails here, at create(), for a missing or malformed key.
            SignatureVerificationInterceptor.parseNetworkPublicKey(networkPublicKey);
            this.port = port;
            this.networkPublicKey = networkPublicKey.strip();
        }

        /**
         * Adds a service to the server.
         *
         * <p>Multiple services can be added by chaining this method.
         *
         * @param service the service implementation
         * @return this builder
         * @throws IllegalArgumentException if service is null
         */
        public Builder withService(BindableService service) {
            if (service == null) {
                throw new IllegalArgumentException(Messages.SERVICE_NULL);
            }
            this.services.add(service);
            return this;
        }

        /**
         * Sets the largest request body accepted, in bytes: the whole HTTP body of a unary call,
         * its 5-byte gRPC prefix included. {@link #DEFAULT_MAX_BODY_SIZE} unless set; a value of 0
         * or less keeps it. A larger body is refused with RESOURCE_EXHAUSTED.
         *
         * @param bytes the maximum size in bytes
         * @return this builder
         */
        public Builder withMaxBodySize(int bytes) {
            this.maxBodySize = bytes > 0 ? bytes : DEFAULT_MAX_BODY_SIZE;
            return this;
        }

        /** The body limit the server will use. */
        int maxBodySize() {
            return maxBodySize;
        }

        /**
         * Sets the largest request body accepted, in bytes; the same as {@link #withMaxBodySize(int)}.
         * The limit now counts the 5-byte gRPC prefix, so a message may be up to {@code bytes - 5} bytes.
         *
         * @param bytes the maximum size in bytes
         * @return this builder
         * @deprecated Use {@link #withMaxBodySize(int)}.
         */
        @Deprecated
        public Builder withMaxInboundMessageSize(int bytes) {
            return withMaxBodySize(bytes);
        }

        /**
         * Sets the maximum inbound metadata (headers) size in bytes.
         *
         * @param bytes the maximum size in bytes
         * @return this builder
         * @throws IllegalArgumentException if bytes is not positive
         */
        public Builder withMaxInboundMetadataSize(int bytes) {
            if (bytes <= 0) {
                throw new IllegalArgumentException(Messages.MAX_INBOUND_METADATA_SIZE_NOT_VALID);
            }
            this.maxInboundMetadataSize = bytes;
            return this;
        }

        /**
         * Sets the SLF4J logger used by the SDK's safety-net interceptors
         * (currently the {@link ResponseValidationInterceptor}).
         *
         * <p>Defaults to {@code LoggerFactory.getLogger(ResponseValidationInterceptor.class)}.
         * Providers can override this to route SDK log output through their own
         * SLF4J configuration (e.g. a provider-specific logger name or a JSON encoder).
         *
         * @param logger the SLF4J logger to use; must not be null
         * @return this builder
         * @throws IllegalArgumentException if {@code logger} is null
         */
        public Builder withLogger(Logger logger) {
            if (logger == null) {
                throw new IllegalArgumentException(String.format(Messages.ARGUMENT_NULL, "logger"));
            }
            this.sdkLogger = logger;
            return this;
        }

        /**
         * Overrides the SDK version reported in health-check response headers.
         *
         * <p>When set, the {@code t0-sdk-version} header and the response-validation log carry
         * this value instead of the version baked into the SDK jar. A null or blank value is
         * ignored: the SDK's own version is reported.
         *
         * @param version the version string to report
         * @return this builder
         */
        public Builder withSdkVersion(String version) {
            if (version != null && !version.isBlank()) {
                this.sdkVersion = version;
            }
            return this;
        }

        /**
         * Sets the handshake timeout.
         *
         * @param timeout the timeout value
         * @param unit    the time unit
         * @return this builder
         * @throws IllegalArgumentException if timeout is not positive or unit is null
         */
        public Builder withHandshakeTimeout(long timeout, TimeUnit unit) {
            if (timeout <= 0) {
                throw new IllegalArgumentException(Messages.HANDSHAKE_TIMEOUT_NOT_VALID);
            }
            if (unit == null) {
                throw new IllegalArgumentException(String.format(Messages.ARGUMENT_NULL, "unit"));
            }
            this.handshakeTimeout = timeout;
            this.handshakeTimeoutUnit = unit;
            return this;
        }

        /**
         * Builds the ProviderServer without starting it.
         *
         * @return the configured ProviderServer (not yet started)
         * @throws IllegalStateException if no services have been added
         */
        public ProviderServer build() {
            if (services.isEmpty()) {
                throw new IllegalStateException(Messages.NO_SERVICE);
            }
            return new ProviderServer(buildGrpcServer());
        }

        /**
         * Builds and starts the ProviderServer.
         *
         * <p>This is the recommended way to create a server.
         *
         * @return the started ProviderServer
         * @throws IOException           if the server fails to start
         * @throws IllegalStateException if no services have been added
         */
        public ProviderServer start() throws IOException {
            ProviderServer providerServer = build();
            providerServer.server.start();
            log.info("Provider server started on port {}", providerServer.getPort());
            return providerServer;
        }

        private Server buildGrpcServer() {
            SignatureVerificationInterceptor verificationInterceptor =
                    new SignatureVerificationInterceptor(networkPublicKey);
            RequestValidationInterceptor requestValidation = new RequestValidationInterceptor();
            ResponseValidationInterceptor responseValidation = new ResponseValidationInterceptor(
                    sdkLogger, sdkVersion != null ? sdkVersion : HealthServiceImpl.SDK_VERSION);

            NettyServerBuilder builder = NettyServerBuilder.forPort(port)
                    // grpc-java limits the message, which the 5-byte gRPC prefix precedes in the body.
                    .maxInboundMessageSize(Math.max(0, maxBodySize - GRPC_PREFIX_SIZE))
                    .maxInboundMetadataSize(maxInboundMetadataSize)
                    .handshakeTimeout(handshakeTimeout, handshakeTimeoutUnit);

            // Validation goes on the typed definition, where it sees the request and response messages;
            // the signature check goes outside useInputStreamMessages, where it sees the request bytes,
            // so it runs before a request is decoded and validated.
            List<String> registeredFqns = new ArrayList<>(services.size() + 1);
            for (BindableService service : services) {
                ServerServiceDefinition originalDefinition = service.bindService();
                registeredFqns.add(originalDefinition.getServiceDescriptor().getName());
                ServerServiceDefinition withInputStream = ServerInterceptors.useInputStreamMessages(
                        ServerInterceptors.intercept(originalDefinition, responseValidation, requestValidation));
                builder.addService(ServerInterceptors.intercept(withInputStream, verificationInterceptor));
            }

            // Health is the only service this transport mounts on its own — see
            // docs/HEALTH_SERVICE.md. It inherits the same signature-verification
            // and validation interceptors, so the probe is signed like any
            // other call, plus one that stamps the SDK identity onto its responses
            // and nothing else's.
            //
            // Appended here and never into Builder.services, so build()'s "at least
            // one service must be added with withService()" check still catches a
            // customer who forgot to register their own.
            registeredFqns.add(HealthGrpc.SERVICE_NAME);
            BindableService healthSvc = new HealthServiceImpl(new HashSet<>(registeredFqns));
            ServerServiceDefinition healthDef = ServerInterceptors.useInputStreamMessages(
                    ServerInterceptors.intercept(healthSvc.bindService(), responseValidation, requestValidation));
            builder.addService(ServerInterceptors.intercept(healthDef,
                    HealthServiceImpl.sdkIdentityInterceptor(sdkVersion), verificationInterceptor));

            return builder.build();
        }
    }

}
