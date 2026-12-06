FROM node:22-alpine AS build
RUN mkdir /app
WORKDIR /app

# yarn.lock MUST be copied too (the package*.json glob doesn't match it):
# without it, `yarn install` re-resolves the caret ranges and can pull
# incompatible newer versions (2026-12-06: fresh resolution grabbed
# vue3-apexcharts 1.11.x, which imports `apexcharts/ssr` — not present in
# apexcharts 4.x — and broke the Rollup build). --frozen-lockfile makes the
# build fail loudly if package.json and yarn.lock ever drift apart.
COPY package.json yarn.lock ./
RUN yarn global add @vue/cli
RUN yarn install --frozen-lockfile

COPY . .
RUN yarn run build


FROM nginx:stable-alpine as production
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]