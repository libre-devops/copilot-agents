# Sources

The scripts are MIT, with this repository. The renderer has no extracted data: it writes what the
role definition holds. `terraform-notes.md` summarises these sources in our own words.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `terraform-notes.md`, azurerm | hashicorp/terraform-provider-azurerm at tag `v5.16.0`, the `role_definition` resource page ([registry](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs/resources/role_definition)) | MPL 2.0 | 2026-12-20 | `5f40c3f64d3fdcd7e256e099c5c3feefae6da53db1fb7904e6a5d5ca78a58b31` | Facts in our own words; no text kept |
| `terraform-notes.md`, module | The custom roles module at tag `1.0.0`, `input.tf` | MIT | 2026-12-20 | `dbe6a6248047dccacb30533bd5f142acb54ad573c3995a3201be92117e674222` | Variable names listed; no text kept |
| `terraform-notes.md`, Azure CLI | MicrosoftDocs/azure-docs at commit `f7b00714dc559976c34e092517f43fa29f577669`, `articles/role-based-access-control/custom-roles-cli.md` ([page](https://learn.microsoft.com/en-us/azure/role-based-access-control/custom-roles-cli)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `dca810818443718fe6935695816db329820fa08d601c38ed10d2479c72751dd3` | Facts in our own words; no text kept |
