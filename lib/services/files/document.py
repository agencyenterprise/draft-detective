from pydantic import BaseModel, Field


class FileDocument(BaseModel):
    """A file's details and its content as markdown.

    It never says where the file is stored, because it is saved in run states
    and returned to clients. To read the file, look its path up by `file_id`
    and ask the storage for it.
    """

    file_name: str = Field(
        description="The original name of the uploaded file, as saved in the user file system"
    )
    file_type: str = Field(description="The MIME type of the uploaded file")
    markdown: str = Field(description="The uploaded file content converted to markdown")
    markdown_token_count: int = Field(
        description="The approximate number of tokens in the markdown content"
    )
    file_id: str = Field(
        description="The UUID of the file record in the database",
    )
