-- Run as a database administrator before starting the listener.
-- Times are stored in UTC when the MariaDB/MySQL session is configured to UTC.
CREATE DATABASE IF NOT EXISTS temperature
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE temperature;

CREATE TABLE IF NOT EXISTS temp_fl (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_name VARCHAR(50) NOT NULL,
    temp DECIMAL(5,2) NOT NULL,
    input_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_sensor_time (user_name, input_time),
    INDEX idx_input_time (input_time)
) ENGINE=InnoDB;
