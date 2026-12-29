using './main.bicep'
param environment = 'dev'
param region = 'westus2'
// Documentation address only. Use your own public IPv4 in an untracked copy.
param allowedIPv4 = '192.0.2.1'
param principalId = ''
param allowWrite = false
param expireStaging = false
