# The synclane MCP server (synclane mcp) in a container, built from this repository. MCP directories such as Glama
# build and run it to list its tools; anyone can run it the same way without the .NET SDK:
#   docker build -t synclane-mcp .
#   docker run -i --rm -v "$PWD:/recipes" synclane-mcp
# It talks over standard input and output and opens no port. Recipes are read and written in /recipes.
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /source
COPY . .
RUN dotnet publish src/SyncLane.Cli -c Release -o /app

FROM mcr.microsoft.com/dotnet/runtime:10.0
WORKDIR /app
COPY --from=build /app .
RUN mkdir /recipes && chown "$APP_UID" /recipes
USER $APP_UID
WORKDIR /recipes
ENTRYPOINT ["dotnet", "/app/SyncLane.Cli.dll", "mcp"]
