# api-gateway image. Build context: lab/api-gateway. Base image from infra/versions.env.
ARG NODE_BASE_IMAGE
FROM ${NODE_BASE_IMAGE}
ENV NODE_ENV=production
WORKDIR /app
COPY package.json package-lock.json .npmrc ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY src ./src
USER node
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD ["wget", "-qO-", "http://127.0.0.1:8080/healthz"]
CMD ["node", "--import", "./src/instrumentation.mjs", "src/server.js"]
