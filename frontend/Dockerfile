# Development server for docker compose. Runs as the unprivileged node user.
FROM node:26-alpine
WORKDIR /web
RUN chown node:node /web
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci
COPY --chown=node:node . .
EXPOSE 5173
CMD ["npx", "vite", "--host", "0.0.0.0"]
