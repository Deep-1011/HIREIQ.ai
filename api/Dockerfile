FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev
COPY src ./src
COPY scripts ./scripts
RUN mkdir -p /data/uploads && chown -R node /data
USER node
ENV NODE_ENV=production
EXPOSE 4000
HEALTHCHECK --interval=10s --timeout=3s --retries=10 CMD wget -qO- http://localhost:4000/api/health || exit 1
CMD ["node", "src/index.js"]
