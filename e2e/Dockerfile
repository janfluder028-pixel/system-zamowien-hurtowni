FROM mcr.microsoft.com/playwright:v1.65.1-noble

WORKDIR /e2e
COPY e2e/package.json e2e/package-lock.json ./
RUN npm ci
COPY e2e/playwright.config.js e2e/warehouse.spec.js ./
CMD ["npm", "test"]
