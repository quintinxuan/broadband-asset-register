import os


# The application defaults to production-safe validation. Individual tests that
# exercise production configuration construct Settings(app_env="production").
os.environ["APP_ENV"] = "test"
