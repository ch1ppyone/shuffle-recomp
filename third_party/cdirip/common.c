/* Modified for Sonic Shuffle Recompiled, 2026-12-26: print error messages literally. */
/* Modified for Sonic Shuffle Recompiled, 2026-12-27: report failure without blocking a launcher pipe. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#ifdef _WIN32
#include <windows.h>
#endif
#include "common.h"

void error_exit(long errcode, char *string)
{

    const char *errmessage = string;

    if (errcode != ERR_GENERIC)
       printf("\n%s: %s\n", string, strerror(errno));  // string is used as Filename

    switch(errcode)
          {
          case ERR_OPENIMAGE:
                   errmessage = "File not found\n\nYou may have typed a wrong name or path to source CDI image";
                   break;
          case ERR_SAVETRACK:
                   errmessage = "Could not save track";
                   break;
          case ERR_READIMAGE:
                   errmessage = "Error reading image";
                   break;
          case ERR_PATH:
                   errmessage = "Could not find destination path";
                   break;
          }

#ifdef _WIN32
    if (GetFileType(GetStdHandle(STD_ERROR_HANDLE)) == FILE_TYPE_CHAR)
        MessageBoxA(NULL, errmessage, NULL, MB_OK | MB_ICONERROR);
#endif
    fputs(errmessage, stdout);
    exit(EXIT_FAILURE);

}
