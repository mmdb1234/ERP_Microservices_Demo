#commerce-service\Dockerfile
FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src

# کپی پروژه فایل
COPY src/CommerceService.Api/CommerceService.Api.csproj .
RUN dotnet restore

# کپی همه فایل‌ها
COPY src/CommerceService.Api/ .
RUN dotnet publish -c Release -o /app

FROM mcr.microsoft.com/dotnet/aspnet:8.0
WORKDIR /app
COPY --from=build /app .

ENV ASPNETCORE_URLS=http://+:5000
EXPOSE 5000

ENTRYPOINT ["dotnet", "CommerceService.Api.dll"]
