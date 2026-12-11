package com.example.acme;

public class TlsSetup {
    // tag::configure[]
    public void configure(Server server) {
        server.tls().keystore("conf/server.keystore").password(System.getenv("KS_PASSWORD"));
    }
    // end::configure[]
}
