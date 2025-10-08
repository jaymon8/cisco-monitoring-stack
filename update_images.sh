#!/bin/bash

# Color output for better readability
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo "======================================"
echo "Docker Image Update Script"
echo "======================================"
echo ""

# Check if docker-compose or docker compose is available
# Test actual functionality, not just existence (to avoid alias issues)
if docker-compose version &> /dev/null 2>&1; then
    COMPOSE_CMD="docker-compose"
elif docker compose version &> /dev/null 2>&1; then
    COMPOSE_CMD="docker compose"
else
    echo -e "${RED}Error: Neither docker-compose nor docker compose is available${NC}"
    exit 1
fi

# Check if jq is available
if ! command -v jq &> /dev/null; then
    echo -e "${RED}Error: jq is required but not installed${NC}"
    echo "Install with: sudo apt-get install jq"
    exit 1
fi

# Check if docker-compose.yml exists
if [ ! -f "docker-compose.yml" ]; then
    echo -e "${RED}Error: docker-compose.yml not found${NC}"
    exit 1
fi

echo -e "${YELLOW}Current images:${NC}"
echo ""

# Get services and their images using jq
services_json=$($COMPOSE_CMD config --format json 2>/dev/null)

if [ -z "$services_json" ]; then
    echo -e "${RED}Error: Could not read services from docker-compose.yml${NC}"
    exit 1
fi

# Check each service
while IFS= read -r line; do
    service=$(echo "$line" | cut -d':' -f1)
    image=$(echo "$line" | cut -d':' -f2- | xargs)

    if [ "$image" = "build" ]; then
        echo -e "${YELLOW}⚠  $service${NC} - Custom build"
    else
        # Get local image ID
        local_id=$(docker image inspect --format='{{.Id}}' "$image" 2>/dev/null | cut -d':' -f2 | cut -c1-12)

        if [ -z "$local_id" ] || [ "$local_id" = "" ]; then
            echo -e "${BLUE}▶  $service${NC} ($image) - ${YELLOW}Not pulled${NC}"
        else
            # Get creation date
            created=$(docker image inspect --format='{{.Created}}' "$image" 2>/dev/null | cut -d'T' -f1)
            echo -e "${BLUE}▶  $service${NC} ($image)"
            echo -e "   Local: $local_id (built: $created)"
        fi
    fi
    echo ""
done < <(echo "$services_json" | jq -r '.services | to_entries[] | "\(.key):\(.value.image // "build")"')

echo "======================================"
echo ""
echo -e "${YELLOW}This script will check for and pull any available updates.${NC}"
read -p "Do you want to check for updates? (y/N) " -n 1 -r
echo ""

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 0
fi

echo ""
echo -e "${YELLOW}Pulling latest images...${NC}"
$COMPOSE_CMD pull

echo ""
echo -e "${YELLOW}Checking which services need updates...${NC}"
echo ""

# Check which services have newer images
services_to_update=()

while IFS= read -r line; do
    service=$(echo "$line" | cut -d':' -f1)
    image=$(echo "$line" | cut -d':' -f2- | xargs)

    # Get container info
    container=$($COMPOSE_CMD ps -q "$service" 2>/dev/null)

    if [ -z "$container" ]; then
        services_to_update+=("$service")
        if [ "$image" = "build" ]; then
            echo -e "${GREEN}✓ $service${NC} - not running, will build and start"
        else
            echo -e "${GREEN}✓ $service${NC} - not running, will start"
        fi
        continue
    fi

    # Get current container's image ID
    container_image_id=$(docker container inspect -f '{{.Image}}' "$container" 2>/dev/null)

    if [ "$image" = "build" ]; then
        # For custom builds, check if the built image exists and matches the running container
        # Get the image name that docker-compose would use for this service
        built_image_name="cisco-monitoring-stack-${service}"
        built_image_id=$(docker image inspect -f '{{.Id}}' "$built_image_name" 2>/dev/null)

        if [ -z "$built_image_id" ]; then
            # No built image exists locally
            services_to_update+=("$service")
            echo -e "${GREEN}✓ $service${NC} - custom build, image not found locally"
        elif [ "$container_image_id" != "$built_image_id" ]; then
            # Built image exists but differs from running container
            services_to_update+=("$service")
            echo -e "${GREEN}✓ $service${NC} - custom build, rebuild needed"
        else
            # Built image matches running container
            echo -e "  $service - up to date"
        fi
    else
        # For pulled images, compare with latest pulled version
        latest_image_id=$(docker image inspect -f '{{.Id}}' "$image" 2>/dev/null)

        if [ "$container_image_id" != "$latest_image_id" ]; then
            services_to_update+=("$service")
            echo -e "${GREEN}✓ $service${NC} - update available"
        else
            echo -e "  $service - up to date"
        fi
    fi
done < <(echo "$services_json" | jq -r '.services | to_entries[] | "\(.key):\(.value.image // "build")"')

echo ""

if [ ${#services_to_update[@]} -eq 0 ]; then
    echo -e "${GREEN}✓ All services are up to date!${NC}"
    exit 0
fi

echo "======================================"
echo -e "${GREEN}Services to update (${#services_to_update[@]}):${NC} ${services_to_update[*]}"
echo ""
read -p "Do you want to update these services? (y/N) " -n 1 -r
echo ""

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Update cancelled."
    exit 0
fi

echo ""
echo -e "${YELLOW}Updating services...${NC}"
echo ""

# Update each service
for service in "${services_to_update[@]}"; do
    image=$(echo "$services_json" | jq -r ".services.${service}.image // \"build\"")
    container=$($COMPOSE_CMD ps -q "$service" 2>/dev/null)

    if [ "$image" = "build" ] || [ -z "$image" ]; then
        # Service with custom build
        echo -e "${GREEN}Rebuilding $service...${NC}"
        $COMPOSE_CMD up -d --build "$service"
    elif [ -n "$container" ]; then
        # Running container needs update
        echo -e "${GREEN}Updating $service...${NC}"
        $COMPOSE_CMD rm -f -s -v "$service"
        $COMPOSE_CMD up -d --remove-orphans "$service"
    else
        # Container not running
        echo -e "${GREEN}Starting $service...${NC}"
        $COMPOSE_CMD up -d "$service"
    fi
done

echo ""
echo -e "${GREEN}✓ Update complete!${NC}"
echo ""
echo -e "${YELLOW}Cleaning up old images...${NC}"
docker image prune -f

echo ""
echo -e "${GREEN}Done!${NC}"
echo "View logs: $COMPOSE_CMD logs -f"
