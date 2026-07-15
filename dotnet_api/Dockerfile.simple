FROM mcr.microsoft.com/dotnet/aspnet:8.0 AS base
WORKDIR /app
EXPOSE 80

FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src
COPY ["EyeDiseaseAPI.csproj", "./"]
RUN dotnet restore "./EyeDiseaseAPI.csproj"
COPY . .
WORKDIR "/src/."
RUN dotnet build "EyeDiseaseAPI.csproj" -c Release -o /app/build

FROM build AS publish
RUN dotnet publish "EyeDiseaseAPI.csproj" -c Release -o /app/publish /p:UseAppHost=false

FROM base AS final
WORKDIR /app
COPY --from=publish /app/publish .
RUN adduser --disabled-password --gecos '' appuser && chown -R appuser /app
USER appuser
ENTRYPOINT ["dotnet", "EyeDiseaseAPI.dll"]
