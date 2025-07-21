function enrich_with_container_metadata(tag, timestamp, record)
    -- 태그에서 컨테이너 ID 추출
    local container_id = string.match(tag, "container%.(.+)")
    if container_id then
        record["container_id"] = container_id
        record["container_id_short"] = string.sub(container_id, 1, 12)
        
        -- config.v2.json 파일에서 메타데이터 읽기
        local config_file = "/var/lib/docker/containers/" .. container_id .. "/config.v2.json"
        local file = io.open(config_file, "r")
        if file then
            local content = file:read("*all")
            file:close()
            
            -- JSON 파싱 (간단한 방법)
            local container_name = string.match(content, '"Name":"([^"]+)"')
            local image_name = string.match(content, '"Image":"([^"]+)"')
            
            if container_name then
                -- '/' 제거
                container_name = string.gsub(container_name, "^/", "")
                record["container_name"] = container_name
            end
            
            if image_name then
                record["image_name"] = image_name
            end
        end
    end
    
    -- 태그 정보도 record에 추가
    record["tag"] = tag
    record["timestamp"] = os.date("!%Y-%m-%dT%H:%M:%S.000Z")
    
    return 1, timestamp, record
end