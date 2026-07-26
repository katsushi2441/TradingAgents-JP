<?php

require_once __DIR__ . '/api_config.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, max-age=0');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');

function tajp_reply($status, $payload) {
    http_response_code($status);
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function tajp_rate_limit($key, $window_seconds, $maximum) {
    $path = sys_get_temp_dir() . '/tajp_' . hash('sha256', $key) . '.json';
    $handle = fopen($path, 'c+');
    if ($handle === false || !flock($handle, LOCK_EX)) {
        return false;
    }
    $raw = stream_get_contents($handle);
    $state = json_decode($raw ?: '{}', true);
    $now = time();
    $start = isset($state['start']) ? (int)$state['start'] : $now;
    $count = isset($state['count']) ? (int)$state['count'] : 0;
    if ($now - $start >= $window_seconds) {
        $start = $now;
        $count = 0;
    }
    $allowed = $count < $maximum;
    if ($allowed) {
        $count++;
    }
    ftruncate($handle, 0);
    rewind($handle);
    fwrite($handle, json_encode(array('start' => $start, 'count' => $count)));
    fflush($handle);
    flock($handle, LOCK_UN);
    fclose($handle);
    return $allowed;
}

function tajp_proxy($method, $path, $body, $timeout) {
    $headers = array(
        'Accept: application/json',
        'Content-Type: application/json',
        'X-TAJP-Token: ' . TAJP_API_TOKEN,
    );
    $curl = curl_init(rtrim(TAJP_API_BASE, '/') . $path);
    curl_setopt($curl, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($curl, CURLOPT_CONNECTTIMEOUT, 10);
    curl_setopt($curl, CURLOPT_TIMEOUT, $timeout);
    curl_setopt($curl, CURLOPT_CUSTOMREQUEST, $method);
    curl_setopt($curl, CURLOPT_HTTPHEADER, $headers);
    if ($body !== null) {
        curl_setopt($curl, CURLOPT_POSTFIELDS, $body);
    }
    $response = curl_exec($curl);
    $status = (int)curl_getinfo($curl, CURLINFO_HTTP_CODE);
    $error = curl_error($curl);
    curl_close($curl);
    if ($response === false || $error !== '') {
        tajp_reply(502, array('detail' => '分析APIへ接続できません'));
    }
    $decoded = json_decode((string)$response, true);
    if (!is_array($decoded)) {
        tajp_reply(502, array('detail' => '分析APIの応答形式が不正です'));
    }
    tajp_reply($status > 0 ? $status : 502, $decoded);
}

$route = isset($_GET['route']) ? (string)$_GET['route'] : '';
$method = isset($_SERVER['REQUEST_METHOD']) ? $_SERVER['REQUEST_METHOD'] : 'GET';

if ($method === 'GET' && $route === '/api/health') {
    tajp_proxy('GET', '/api/health', null, 15);
}

// 共有URL用: 単一の分析結果は誰でも読める(結果IDを知っている人だけ)。
if ($method === 'GET' && preg_match('#^/api/analyses/([A-Za-z0-9\-]{6,64})$#', $route, $m)) {
    $ip = isset($_SERVER['REMOTE_ADDR']) ? $_SERVER['REMOTE_ADDR'] : 'unknown';
    if (!tajp_rate_limit('get:' . $ip, 60, 20)) {
        tajp_reply(429, array('detail' => '読み込みが多すぎます。1分後に再試行してください'));
    }
    tajp_proxy('GET', '/api/analyses/' . $m[1], null, 30);
}

if ($method !== 'POST' || $route !== '/api/analyses') {
    tajp_reply(404, array('detail' => 'この公開APIでは利用できない操作です'));
}

$ip = isset($_SERVER['REMOTE_ADDR']) ? $_SERVER['REMOTE_ADDR'] : 'unknown';
if (!tajp_rate_limit('ip:' . $ip, 120, 1)) {
    tajp_reply(429, array('detail' => '連続実行を制限しています。2分後に再試行してください'));
}
if (!tajp_rate_limit('global:' . gmdate('Y-m-d'), 86400, 30)) {
    tajp_reply(429, array('detail' => '本日の公開分析上限に達しました'));
}

$body = file_get_contents('php://input');
if ($body === false || strlen($body) > 12000) {
    tajp_reply(413, array('detail' => '入力が大きすぎます'));
}
$decoded = json_decode($body, true);
if (!is_array($decoded) || !isset($decoded['symbol'])) {
    tajp_reply(400, array('detail' => '分析入力のJSONを確認してください'));
}

tajp_proxy('POST', '/api/analyses', $body, 650);
