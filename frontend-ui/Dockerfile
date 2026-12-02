FROM nginx:1.27-alpine
COPY index.html /usr/share/nginx/html/index.html
EXPOSE 8000
CMD ["sh", "-c", "sed -i 's/listen       80;/listen       8000;/g' /etc/nginx/conf.d/default.conf && nginx -g 'daemon off;'"]
