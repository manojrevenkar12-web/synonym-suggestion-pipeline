# The query-expansion service. Build from the repository root: docker build -t qu-server .
FROM golang:1.24-alpine AS build
WORKDIR /src
COPY service/go.mod ./
RUN go mod download
COPY service/ ./
RUN go test ./... && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/qu-server ./cmd/qu-server

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/qu-server /qu-server
COPY service/testdata/rules.json /data/rules.json
COPY service/testdata/catalog.json /data/catalog.json
ENV QU_RULES=/data/rules.json QU_CATALOG=/data/catalog.json QU_ADDR=:8080
EXPOSE 8080
USER nonroot
ENTRYPOINT ["/qu-server"]
