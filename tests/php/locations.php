<?php
define('ABSPATH', __DIR__);
define('TIT_PATH', __DIR__ . '/../../wordpress-plugin/talent-intelligence-tracker/');
require TIT_PATH . 'includes/locations.php';
$out = array();
foreach (array_slice($argv, 1) as $id) $out[$id] = tit_locations_resolve($id);
$out['chain'] = tit_locations_chain($argv[1]);
echo json_encode($out);
