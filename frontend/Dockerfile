# The Trinity portal. Built once, then served by the small Next.js standalone server.

FROM node:26-alpine AS dependencies
WORKDIR /portal
COPY package.json package-lock.json ./
RUN npm ci

FROM node:26-alpine AS build
WORKDIR /portal
COPY --from=dependencies /portal/node_modules ./node_modules
COPY . .
# Next.js puts NEXT_PUBLIC_ values into the browser bundle at build time.
ARG NEXT_PUBLIC_SUPABASE_ANON_KEY
ENV NEXT_PUBLIC_SUPABASE_ANON_KEY=$NEXT_PUBLIC_SUPABASE_ANON_KEY
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:26-alpine AS runtime
WORKDIR /portal
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV HOSTNAME=0.0.0.0
ENV PORT=3000
# The node image already has an unprivileged "node" user; the portal runs as that user, never as root.
COPY --from=build --chown=node:node /portal/.next/standalone ./
COPY --from=build --chown=node:node /portal/.next/static ./.next/static
COPY --from=build --chown=node:node /portal/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
