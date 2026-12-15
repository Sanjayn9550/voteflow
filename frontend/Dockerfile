FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

FROM httpd:2.4-alpine
# Turn on the modules Apache needs for proxying and WebSockets
RUN sed -i \
      -e 's/^#\(LoadModule proxy_module\)/\1/' \
      -e 's/^#\(LoadModule proxy_http_module\)/\1/' \
      -e 's/^#\(LoadModule proxy_wstunnel_module\)/\1/' \
      -e 's/^#\(LoadModule rewrite_module\)/\1/' \
      /usr/local/apache2/conf/httpd.conf \
 && echo "Include conf/voteflow.conf" >> /usr/local/apache2/conf/httpd.conf
COPY voteflow.conf /usr/local/apache2/conf/voteflow.conf
COPY --from=build /app/dist/ /usr/local/apache2/htdocs/
EXPOSE 80
