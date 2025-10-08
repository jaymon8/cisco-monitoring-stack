#!/bin/bash

# Color output for better readability
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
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

# Check if docker-compose.yml exists
if [ ! -f "docker-compose.yml" ]; then
    echo -e "${RED}Error: docker-compose.yml not found${NC}"
    exit 1
fi

# Function to get image digest from Docker Hub
get_remote_digest() {
    local image=$1
    local tag=${2:-latest}

    # Remove registry prefix if present
    image=${image#docker.io/}

    # Split image into repository and name
    if [[ $image == *"/"* ]]; then
        repo=$(echo $image | cut -d'/' -f1)
        name=$(echo $image | cut -d'/' -f2)
    else
        repo="library"
        name=$image
    fi

    # Query Docker Hub API for manifest
    local token
    token=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:${repo}/${name}:pull" | grep -o '"token":"[^"]*' | cut -d'"' -f4)

    if [ -z "$token" ]; then
        echo ""
        return 1
    fi

    local digest
    digest=$(curl -s -H "Authorization: Bearer $token" \
        -H "Accept: application/vnd.docker.distribution.manifest.v2+json" \
        "https://registry-1.docker.io/v2/${repo}/${name}/manifests/${tag}" | \
        grep -o '"digest":"sha256:[^"]*' | cut -d'"' -f4 | head -1)

    echo "$digest"
}

# Function to get local image digest
get_local_digest() {
    local image=$1
    docker image inspect --format='{{index .RepoDigests 0}}' "$image" 2>/dev/null | grep -o 'sha256:[a-f0-9]*' || echo ""
}

# Function to compare image IDs (fallback method)
compare_image_ids() {
    local container_image_id
    local latest_image_id
    container_image_id=$(docker container inspect -f '{{.Image}}' "$1" 2>/dev/null)
    latest_image_id=$(docker image inspect -f '{{.Id}}' "$2" 2>/dev/null)

    if [ "$container_image_id" == "$latest_image_id" ]; then
        return 0
    else
        return 1
    fi
}

echo -e "${YELLOW}Checking for image updates...${NC}"
echo ""

# Get list of services from docker-compose.yml
services=$($COMPOSE_CMD config --services 2>/dev/null)

if [ -z "$services" ]; then
    echo -e "${RED}Error: Could not read services from docker-compose.yml${NC}"
    exit 1
fi

# Track if any updates are needed
updates_needed=false
declare -a services_to_update

# Check each service for updates
for service in $services; do
    # Get image name from docker-compose.yml
    image=$($COMPOSE_CMD config | grep -A 10 "^  $service:" | grep "image:" | awk '{print $2}' | head -1)

    if [ -z "$image" ]; then
        # Service uses build instead of image
        echo -e "${YELLOW}⚠ ${service}: Uses custom build, will be rebuilt${NC}"
        services_to_update+=("$service")
        updates_needed=true
        continue
    fi

    # Split image and tag
    if [[ $image == *":"* ]]; then
        img_name=$(echo $image | cut -d':' -f1)
        img_tag=$(echo $image | cut -d':' -f2)
    else
        img_name=$image
        img_tag="latest"
    fi

    echo -n "Checking $service ($img_name:$img_tag)... "

    # Get remote and local digests
    remote_digest=$(get_remote_digest "$img_name" "$img_tag")
    local_digest=$(get_local_digest "$image")

    if [ -z "$local_digest" ]; then
        echo -e "${GREEN}New image (not pulled yet)${NC}"
        services_to_update+=("$service")
        updates_needed=true
    elif [ -z "$remote_digest" ]; then
        # Fallback to docker-compose pull check
        echo -e "${YELLOW}Unable to check remote, will pull to verify${NC}"
        services_to_update+=("$service")
        updates_needed=true
    elif [ "$remote_digest" != "$local_digest" ]; then
        echo -e "${GREEN}Update available!${NC}"
        services_to_update+=("$service")
        updates_needed=true
    else
        echo -e "Up to date"
    fi
done

echo ""

if [ "$updates_needed" = false ]; then
    echo -e "${GREEN}✓ All images are up to date!${NC}"
    exit 0
fi

echo -e "${YELLOW}Updates available for: ${services_to_update[*]}${NC}"
echo ""
read -p "Do you want to update these services? (y/N) " -n 1 -r
echo ""

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Update cancelled."
    exit 0
fi

echo ""
echo -e "${YELLOW}Pulling latest images...${NC}"
$COMPOSE_CMD pull

echo ""
echo -e "${YELLOW}Updating containers...${NC}"

containers_updated=false
for service in "${services_to_update[@]}"; do
    container=$($COMPOSE_CMD ps -q "$service" 2>/dev/null)
    image=$($COMPOSE_CMD config | grep -A 10 "^  $service:" | grep "image:" | awk '{print $2}' | head -1)

    # Check if container needs update
    if [ -n "$container" ] && [ -n "$image" ]; then
        if ! compare_image_ids "$container" "$image"; then
            containers_updated=true
            echo -e "${GREEN}Updating $service...${NC}"
            $COMPOSE_CMD rm -f -s -v "$service"
            $COMPOSE_CMD up -d --remove-orphans "$service"
        fi
    elif [ -n "$container" ]; then
        # Service with custom build
        containers_updated=true
        echo -e "${GREEN}Rebuilding $service...${NC}"
        $COMPOSE_CMD up -d --build "$service"
    else
        # Container not running, just start it
        echo -e "${GREEN}Starting $service...${NC}"
        $COMPOSE_CMD up -d "$service"
        containers_updated=true
    fi
done

echo ""
if [ "$containers_updated" = true ]; then
    echo -e "${GREEN}✓ Containers updated successfully!${NC}"

    # Remove old, dangling images
    echo ""
    echo -e "${YELLOW}Cleaning up old images...${NC}"
    docker image prune -f

    echo ""
    echo -e "${GREEN}Update complete!${NC}"
    echo ""
    echo "To view logs: $COMPOSE_CMD logs -f"
else
    echo -e "${YELLOW}No container updates were necessary.${NC}"
fi
