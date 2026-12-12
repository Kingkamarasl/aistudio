FROM node:20-alpine
WORKDIR /app

COPY package*.json ./
# npm ci requires a committed lockfile; install is used until the lockfile is added.
RUN npm install --no-audit --no-fund

COPY . .
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
ENV NODE_ENV=production

RUN npm run build
EXPOSE 3000
CMD ["npm", "run", "start"]
