# Bygg
FROM node:24-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Servera med nginx
FROM nginx:1.31-alpine
# nginx.conf är en mall: ${ANONYM_LASNING} och ${WEBBANALYS_TOKEN} fylls i när containern startar och blir
# conf.d/default.conf. Utan token ingen besöksstatistik (#242).
# Utan värde är läsningen stängd (noindex). Filtret gör att bara de variablerna byts ut.
ENV ANONYM_LASNING=false WEBBANALYS_TOKEN="" NGINX_ENVSUBST_FILTER="^(ANONYM_LASNING|WEBBANALYS_TOKEN)$"
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 80
