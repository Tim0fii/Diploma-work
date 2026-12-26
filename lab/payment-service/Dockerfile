# payment-service image. Build context: lab/payment-service. Build image from infra/versions.env.
ARG GO_BUILD_IMAGE

FROM ${GO_BUILD_IMAGE} AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY *.go ./
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/payment-service .

# Static binary on an empty base image: nothing else to pin or patch.
FROM scratch
COPY --from=build /out/payment-service /payment-service
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD ["/payment-service", "-healthcheck"]
ENTRYPOINT ["/payment-service"]
