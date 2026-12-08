# How to deploy the text-only app to Azure App Service

The cloud build runs the web app without voice, because the speech models need a GPU. An Azure DevOps pipeline zips the app and deploys it to App Service on every push to `main`.

> **Before you deploy:** the pipeline still targets the old folder layout, and the app's package imports don't work from inside the app folder. Fix both first; see [known issues](troubleshoot.md#known-issues) KI-01 and KI-02. The steps below are correct once those are fixed.

## 1. Create the App Service (one time)

In the Azure portal, create a **Web App**:

| Setting | Value |
| --- | --- |
| Publish | Code |
| Runtime stack | Python 3.11 |
| Operating system | Linux |
| Pricing plan | Basic B1 or higher |

Free (F1) has no Always On and a daily CPU quota, so the app cold-starts slowly and can stop mid-day.

## 2. Configure it

Under **Settings → Configuration → General settings**, set the startup command so Streamlit listens on port 8000. Run it from the folder that contains `mock_ai/`:

```bash
python -m streamlit run mock_ai/mock_interviewer/app.py --server.port 8000 --server.address 0.0.0.0 --server.headless true
```

Under **Application settings**, add:

| Name | Value |
| --- | --- |
| `WEBSITES_PORT` | `8000` |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true` |
| `LLM_PROVIDER` | `claude` or `groq` |
| `ANTHROPIC_API_KEY` or `GROQ_API_KEY` | your key |
| `TAVILY_API_KEY` | your key |

Keys live only here, never in the repository or the pipeline.

## 3. Connect Azure DevOps

1. Go to [dev.azure.com](https://dev.azure.com), not the Azure portal, and open or create a project.
2. **Project settings → Service connections → New → Azure Resource Manager**, scoped to the App Service's resource group. Note its name.
3. **Pipelines → New pipeline**, choose the repository, then **Existing Azure Pipelines YAML file**.

## 4. Point the pipeline at your app

In `azure-pipelines.yml`, set:

- `webAppName`: the App Service name (the part before `.azurewebsites.net`)
- `azureSubscription`: the service connection name
- `rootFolderOrFile`: the folder to package, matching the new layout

Push to `main`, or run the pipeline manually.

## 5. Check it

Open `https://<app-name>.azurewebsites.net`. The setup form should load. The first start after a deploy takes a minute while dependencies install.

Not loading? Check **App Service → Log stream**, then [troubleshoot](troubleshoot.md).
