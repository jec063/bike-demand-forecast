targetScope = 'subscription'

@allowed(['dev', 'test'])
param environment string = 'dev'
param region string = 'westus2'
@minLength(3)
@maxLength(24)
param accountName string = 'bike${environment}${uniqueString(subscription().id,environment)}'
param allowedIPv4 string
@description('Entra object ID, empty skips role creation')
param principalId string = ''
@allowed(['User', 'ServicePrincipal'])
param principalType string = 'User'
param allowWrite bool = false
param expireStaging bool = false

var tags = {
  project: 'bike-demand-forecast'
  environment: environment
  purpose: 'storage-verification'
}
resource group 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: 'rg-bike-lake-${environment}'
  location: region
  tags: tags
}
module storage 'storage.bicep' = {
  name: 'bike-storage-${environment}'
  scope: group
  params: {
    name: accountName
    location: region
    tags: tags
    allowedIPv4: allowedIPv4
    principalId: principalId
    principalType: principalType
    allowWrite: allowWrite
    expireStaging: expireStaging
  }
}
output account string = storage.outputs.account
output resourceGroup string = group.name
